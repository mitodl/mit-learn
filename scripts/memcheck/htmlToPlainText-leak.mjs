/**
 * Asserts that htmlToPlainText retains no memory per call.
 *
 * standardizeMetadata calls it on every server-rendered page, so anything it
 * holds on to accumulates for the life of the pod. It previously held about
 * 2 KB a render, which crashed the SSR pods on V8's heap limit roughly weekly
 * (https://github.com/mitodl/mit-learn/issues/4425). The cause was jsdom, of
 * which isomorphic-dompurify builds one window at module load and reuses for
 * the life of the process: on jsdom 28 and below every render left nodes behind
 * under that permanent global root. jsdom 31 does not
 * (https://github.com/kkomelin/isomorphic-dompurify/issues/368).
 *
 * This guard exists because that class of regression is invisible to the unit
 * tests - the output was correct throughout - and invisible in production until
 * a pod survives long enough to die of it. A dependency bump is exactly the
 * kind of change that can reintroduce it silently.
 *
 * Method: run the real htmlToPlainText in a loop, forcing a full GC before
 * each measurement so we record RETAINED memory rather than garbage. Sample
 * repeatedly so the shape is visible: a leak is a straight line, a one-time
 * cache fill is a curve that flattens.
 *
 * The control arm matters as much as the test arm. It runs the same function
 * over markup-free input, which takes the early-return fast path and never
 * reaches the sanitizer. If both arms grow, the harness is measuring noise and
 * the result means nothing.
 *
 * Exits non-zero when retention is detected, so it can gate a change rather
 * than be eyeballed.
 *
 * Run it via scripts/memcheck/run.sh, which bundles the TypeScript and runs
 * this on node:24-alpine (the production runtime) with --expose-gc.
 */

import v8 from "node:v8"
import fs from "node:fs"
import { htmlToPlainText } from "./htmlToPlainText.bundle.mjs"

const ITERATIONS = Number(process.env.ITERATIONS ?? 100_000)
const SAMPLES = Number(process.env.SAMPLES ?? 10)
const ARM = process.env.ARM ?? "markup"
const CORPUS_FILE = process.env.CORPUS_FILE
const SNAPSHOT_DIR = process.env.SNAPSHOT_DIR

/**
 * What the leak in #4425 measured, kept as the scale a failure is reported
 * against: ~168 MB/day/pod at ~3,030 requests/hour/pod worked out to ~2,300
 * bytes retained per render, and this harness reproduced 2,024 against a real
 * corpus.
 */
const PRODUCTION_BYTES_PER_REQUEST = 2300

/** ~3,030 requests/hour/pod, measured from the production request log. */
const RENDERS_PER_POD_PER_DAY = 72_700

const MB = 1024 * 1024

/**
 * Synthetic descriptions shaped like the real ones: a few hundred bytes of
 * prose wrapped in the block tags htmlToPlainText looks for, plus entities so
 * the decode path runs. Distinct per index so nothing can dedupe on content —
 * a corpus of one identical string would be a different (and easier) test than
 * production traffic.
 */
const makeHtmlCorpus = (n) =>
  Array.from({ length: n }, (_, i) => {
    const topic = `Topic ${i}`
    return [
      `<p>This course covers ${topic} &amp; its applications in science &amp; engineering.</p>`,
      `<p>Students will study <strong>core principles</strong>, <em>methods</em>, and <a href="https://example.edu/${i}">further reading</a>.</p>`,
      "<ul>",
      `<li>Unit ${i}.1 &mdash; foundations and notation</li>`,
      `<li>Unit ${i}.2 &mdash; worked problems &lt;with examples&gt;</li>`,
      `<li>Unit ${i}.3 &mdash; assessment &amp; review</li>`,
      "</ul>",
      `<blockquote>Prerequisite: 18.0${i % 10} or permission of instructor.</blockquote>`,
    ].join("")
  })

/** Markup-free input: no `<` and no `&`, so htmlToPlainText returns early. */
const makePlainCorpus = (n) =>
  Array.from({ length: n }, (_, i) =>
    `This course covers Topic ${i} and its applications in science and engineering. `.repeat(
      6,
    ),
  )

/**
 * Strip markup so real descriptions take the fast path. Without this the
 * control arm fed a real corpus would run the same parses as the test arm and
 * stop being a control at all.
 */
const defang = (html) =>
  html
    .replace(/<[^>]*>/g, " ")
    .replace(/&[a-zA-Z#0-9]+;/g, " ")
    .replace(/[<&]/g, " ")

const loadCorpus = () => {
  if (CORPUS_FILE) {
    const parsed = JSON.parse(fs.readFileSync(CORPUS_FILE, "utf8"))
    const items = Array.isArray(parsed) ? parsed : parsed.results
    const descriptions = items
      .map((item) => (typeof item === "string" ? item : item?.description))
      .filter((d) => typeof d === "string" && d.length > 0)
    if (descriptions.length === 0) {
      throw new Error(`No usable descriptions in ${CORPUS_FILE}`)
    }
    return ARM === "fastpath" ? descriptions.map(defang) : descriptions
  }
  return ARM === "fastpath" ? makePlainCorpus(200) : makeHtmlCorpus(200)
}

/**
 * Force collection and let finalizers run. One gc() is not enough: V8 needs
 * several passes to settle weak references, and a microtask turn in between
 * lets anything queued actually run before we measure.
 */
const settle = async () => {
  for (let i = 0; i < 4; i++) {
    global.gc()
    await new Promise((resolve) => setTimeout(resolve, 50))
  }
}

const sample = () => {
  const mem = process.memoryUsage()
  return {
    heapUsed: mem.heapUsed,
    heapTotal: mem.heapTotal,
    external: mem.external,
    arrayBuffers: mem.arrayBuffers,
    rss: mem.rss,
  }
}

/** Least-squares slope of heapUsed against call count, in bytes per call. */
const slopeBytesPerCall = (points) => {
  const n = points.length
  if (n < 2) return NaN
  const meanX = points.reduce((sum, p) => sum + p.calls, 0) / n
  const meanY = points.reduce((sum, p) => sum + p.heapUsed, 0) / n
  let num = 0
  let den = 0
  for (const p of points) {
    num += (p.calls - meanX) * (p.heapUsed - meanY)
    den += (p.calls - meanX) ** 2
  }
  return den === 0 ? NaN : num / den
}

/**
 * How straight is the line? A sustained leak tracks calls almost perfectly
 * (r^2 near 1). A cache that fills once and stops curves away from the fit.
 */
const rSquared = (points, slope) => {
  const n = points.length
  const meanX = points.reduce((sum, p) => sum + p.calls, 0) / n
  const meanY = points.reduce((sum, p) => sum + p.heapUsed, 0) / n
  const intercept = meanY - slope * meanX
  let ssRes = 0
  let ssTot = 0
  for (const p of points) {
    ssRes += (p.heapUsed - (slope * p.calls + intercept)) ** 2
    ssTot += (p.heapUsed - meanY) ** 2
  }
  return ssTot === 0 ? NaN : 1 - ssRes / ssTot
}

const fmtMB = (bytes) => (bytes / MB).toFixed(1).padStart(8)

const writeSnapshot = (label) => {
  if (!SNAPSHOT_DIR) return
  const path = `${SNAPSHOT_DIR}/${ARM}-${label}.heapsnapshot`
  v8.writeHeapSnapshot(path)
  console.log(`  wrote ${path}`)
}

const main = async () => {
  const corpus = loadCorpus()
  const perSample = Math.floor(ITERATIONS / SAMPLES)

  console.log(`arm:        ${ARM}`)
  console.log(`node:       ${process.version}`)
  // The markup fraction is the calibration fact: only inputs containing `<`
  // or `&` reach the parser, so a corpus that is 30% markup retains ~30% of
  // what a 100%-markup corpus would.
  const withMarkup = corpus.filter((d) => /[<&]/.test(d)).length
  const markupPct = ((withMarkup / corpus.length) * 100).toFixed(0)
  const meanBytes = Math.round(
    corpus.reduce((sum, d) => sum + d.length, 0) / corpus.length,
  )

  console.log(
    `corpus:     ${corpus.length} descriptions${CORPUS_FILE ? ` from ${CORPUS_FILE}` : " (synthetic)"}`,
  )
  console.log(
    `            ${withMarkup} with markup (${markupPct}%), mean ${meanBytes} bytes`,
  )
  console.log(
    `iterations: ${ITERATIONS.toLocaleString()} in ${SAMPLES} samples`,
  )
  console.log(
    `heap limit: ${fmtMB(v8.getHeapStatistics().heap_size_limit).trim()} MB`,
  )
  console.log()

  // Warm up before the baseline so one-time costs — JIT, lazily-built parser
  // tables, and on an older revision the jsdom window itself — land before
  // measurement starts and are not mistaken for growth.
  const warmup = Math.min(2000, corpus.length * 5)
  for (let i = 0; i < warmup; i++) htmlToPlainText(corpus[i % corpus.length])

  await settle()
  const baseline = sample()
  writeSnapshot("before")

  console.log("     calls   heapUsed(MB)   delta(MB)   external(MB)    rss(MB)")
  console.log(
    `${(0).toLocaleString().padStart(10)}   ${fmtMB(baseline.heapUsed)}      ${fmtMB(0)}   ${fmtMB(baseline.external)}  ${fmtMB(baseline.rss)}`,
  )

  const points = []
  let calls = 0
  let checksum = 0

  for (let s = 0; s < SAMPLES; s++) {
    for (let i = 0; i < perSample; i++) {
      // Consume the result so the call cannot be optimized away.
      checksum += htmlToPlainText(corpus[calls % corpus.length]).length
      calls++
    }
    await settle()
    const now = sample()
    points.push({ calls, heapUsed: now.heapUsed })
    console.log(
      `${calls.toLocaleString().padStart(10)}   ${fmtMB(now.heapUsed)}   ${fmtMB(now.heapUsed - baseline.heapUsed)}   ${fmtMB(now.external)}  ${fmtMB(now.rss)}`,
    )
  }

  writeSnapshot("after")

  const final = points.at(-1)
  const retained = final.heapUsed - baseline.heapUsed
  const bytesPerCall = slopeBytesPerCall(points)
  const fit = rSquared(points, bytesPerCall)

  console.log()
  console.log(
    `retained:       ${(retained / MB).toFixed(1)} MB over ${calls.toLocaleString()} calls`,
  )
  console.log(
    `per call:       ${bytesPerCall.toFixed(0)} bytes (least-squares slope)`,
  )
  console.log(`linearity r^2:  ${fit.toFixed(4)}`)
  console.log(`checksum:       ${checksum}`)
  console.log()

  // At the 20,000-call default this is 2 MB across the run, which clears
  // sampling noise. It sits well below the ~2.3 KB/call the leak in #4425
  // measured, but a regression an order of magnitude smaller than that one
  // needs a larger ITERATIONS to separate from noise - the r^2 in the output
  // is what says whether a given run had the resolution to tell.
  const LEAK_THRESHOLD_BYTES_PER_CALL = 100

  if (bytesPerCall < LEAK_THRESHOLD_BYTES_PER_CALL) {
    console.log(`PASS: flat. No meaningful retention in the "${ARM}" arm.`)
    return 0
  }

  const perDay = (bytesPerCall * RENDERS_PER_POD_PER_DAY) / MB
  if (fit > 0.9) {
    console.log(
      `FAIL: linear growth, ${bytesPerCall.toFixed(0)} bytes/call (r^2 ${fit.toFixed(3)}).`,
    )
    console.log(
      `      At ~${RENDERS_PER_POD_PER_DAY.toLocaleString()} renders/pod/day that is ${perDay.toFixed(0)} MB/day/pod.`,
    )
    console.log(
      `      For scale, the leak in #4425 was ~${PRODUCTION_BYTES_PER_REQUEST} bytes/render.`,
    )
  } else {
    console.log(
      `FAIL: grows at ${bytesPerCall.toFixed(0)} bytes/call but not linearly (r^2 ${fit.toFixed(3)}),`,
    )
    console.log(
      "      which looks more like a cache filling to a ceiling than an unbounded",
    )
    console.log("      leak. Raise ITERATIONS to see whether it flattens.")
  }
  return 1
}

process.exitCode = await main()
