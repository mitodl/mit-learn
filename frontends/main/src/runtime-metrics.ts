/**
 * Node.js memory and GC metrics, exported over OTLP to Alloy -> Grafana.
 *
 * Container memory (working set) only says the pod is growing. These metrics
 * split that growth by where the memory lives, which is what separates a
 * JavaScript leak from a leak in V8 or native code that a third-party library
 * brought in:
 *
 * - JS heap, retained objects. `ol.v8js.memory.heap.used_after_gc` is heap
 *   used right after each major (mark-compact) GC, i.e. what is still
 *   reachable. A floor that ratchets up across GCs means something (our code
 *   or a library's JS, such as a module-level cache) keeps references.
 *   `ol.v8js.memory.heap.space.used_after_gc` splits that floor per space:
 *   old_space rising is many small retained objects, large_object_space
 *   rising is big strings or arrays. Most allocations between the GC and the
 *   reading land in new_space, so the old_space floor is the least inflated.
 *   `v8js.memory.heap.used` per space says which space grows: old_space for
 *   ordinary objects, large_object_space for big strings and arrays (cached
 *   HTML or JSON payloads), code_space for compiled code, which keeps growing
 *   when code is generated at runtime (`new Function`, template compilers).
 *
 * - Off-heap but V8-tracked. `ol.nodejs.memory.external` and
 *   `ol.nodejs.memory.array_buffers` count Buffer and ArrayBuffer backing
 *   stores and memory that native addons report to V8. Growth here with a flat
 *   heap floor is usually response bodies or Buffers held past their request.
 *
 * - Native, invisible to V8. `process.memory.usage` (RSS) minus the heap's
 *   committed size, `external` and `ol.v8js.memory.malloced` (V8's own
 *   malloc, in neither of the others) is memory that libraries malloc
 *   themselves: sharp/libvips (Next's image optimizer), other native addons,
 *   or allocator fragmentation. A rising residual with a flat heap floor is a
 *   native leak, not a JS one.
 *
 * - V8 internals that libraries leak. `ol.v8js.contexts` counts V8 native
 *   contexts. Each jsdom window or `vm.createContext()` is one
 *   (isomorphic-dompurify builds one jsdom window when it is first imported
 *   on the server), so a climbing count means windows or contexts are created
 *   and never released; a sustained `detached` count means a
 *   context was disposed but something still references it.
 *   `ol.v8js.global_handles.used` grows when native code holds persistent
 *   handles to JS objects and never frees them.
 *
 * - `v8js.gc.duration` by type, so GC storms (a heap pinned at its limit) line
 *   up against probe timeouts and request latency.
 *
 * Metrics only localize a leak to one of those buckets. Saying which library
 * holds the objects in a JS heap leak still takes a heap snapshot diff.
 *
 * Names in the `v8js.` and `process.` namespaces follow the OpenTelemetry
 * semantic conventions (runtime/v8js-metrics.md and process metrics). The rest
 * have no convention and carry an `ol.` prefix so a future convention cannot
 * collide with them.
 */

import type { Attributes, Meter } from "@opentelemetry/api"
import { metrics } from "@opentelemetry/api"
import { OTLPMetricExporter } from "@opentelemetry/exporter-metrics-otlp-http"
import { resourceFromAttributes } from "@opentelemetry/resources"
import type { Resource } from "@opentelemetry/resources"
import {
  ConsoleMetricExporter,
  MeterProvider,
  PeriodicExportingMetricReader,
} from "@opentelemetry/sdk-metrics"
import type { PushMetricExporter } from "@opentelemetry/sdk-metrics"
import { PHASE_PRODUCTION_BUILD } from "next/constants"
import { hostname } from "node:os"
import {
  PerformanceObserver,
  constants as perfConstants,
} from "node:perf_hooks"
import v8 from "node:v8"
import { buildResource } from "./otel-setup"
import { hasOtlpMetricsEndpointConfig } from "./otel-utils"

export const METER_NAME = "mit-learn-nextjs-runtime"

/** Bucket boundaries the semantic conventions advise for v8js.gc.duration. */
export const GC_DURATION_BUCKETS_SECONDS = [
  0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5, 7.5, 10,
]

/** Default export interval, the OTel spec's default for OTEL_METRIC_EXPORT_INTERVAL. */
const DEFAULT_EXPORT_INTERVAL_MS = 60_000
/** Default export timeout, the OTel spec's default for OTEL_METRIC_EXPORT_TIMEOUT. */
const DEFAULT_EXPORT_TIMEOUT_MS = 30_000

const GC_TYPES: Record<number, string> = {
  [perfConstants.NODE_PERFORMANCE_GC_MAJOR]: "major",
  [perfConstants.NODE_PERFORMANCE_GC_MINOR]: "minor",
  [perfConstants.NODE_PERFORMANCE_GC_INCREMENTAL]: "incremental",
  [perfConstants.NODE_PERFORMANCE_GC_WEAKCB]: "weakcb",
}

/**
 * Register the memory and GC instruments on `meter`.
 *
 * Every gauge is read from one snapshot per collection (a batch callback), so
 * RSS, heap and external values on a datapoint are from the same instant and
 * can be subtracted from each other in PromQL.
 *
 * Returns a function that disconnects the GC observer, for tests and shutdown.
 */
export function registerRuntimeMetrics(meter: Meter): () => void {
  const heapUsed = meter.createObservableUpDownCounter(
    "v8js.memory.heap.used",
    { unit: "By", description: "Heap memory used, per V8 heap space." },
  )
  const heapSpaceSize = meter.createObservableUpDownCounter(
    "v8js.memory.heap.space.size",
    {
      unit: "By",
      description: "Heap memory reserved for a V8 heap space.",
    },
  )
  const heapSpaceAvailable = meter.createObservableUpDownCounter(
    "v8js.memory.heap.space.available_size",
    { unit: "By", description: "Heap space available, per V8 heap space." },
  )
  const heapSpacePhysical = meter.createObservableUpDownCounter(
    "v8js.memory.heap.space.physical_size",
    { unit: "By", description: "Committed size of a V8 heap space." },
  )
  const rss = meter.createObservableUpDownCounter("process.memory.usage", {
    unit: "By",
    description: "Resident set size of the Node.js process.",
  })
  const heapLimit = meter.createObservableGauge("ol.v8js.memory.heap.limit", {
    unit: "By",
    description:
      "V8 heap size limit (--max-old-space-size plus young generation).",
  })
  const external = meter.createObservableGauge("ol.nodejs.memory.external", {
    unit: "By",
    description:
      "Memory outside the V8 heap that V8 tracks: Buffer and ArrayBuffer " +
      "backing stores and allocations native addons report to V8.",
  })
  const arrayBuffers = meter.createObservableGauge(
    "ol.nodejs.memory.array_buffers",
    {
      unit: "By",
      description:
        "Memory for ArrayBuffers and SharedArrayBuffers, including Buffers. " +
        "A subset of ol.nodejs.memory.external.",
    },
  )
  const malloced = meter.createObservableGauge("ol.v8js.memory.malloced", {
    unit: "By",
    description: "Memory V8 itself allocated with malloc, outside the heap.",
  })
  const heapAfterGc = meter.createObservableGauge(
    "ol.v8js.memory.heap.used_after_gc",
    {
      unit: "By",
      description:
        "Heap used, sampled right after the most recent major GC: the " +
        "memory still reachable. A rising floor is a JS heap leak.",
    },
  )
  const heapSpaceAfterGc = meter.createObservableGauge(
    "ol.v8js.memory.heap.space.used_after_gc",
    {
      unit: "By",
      description:
        "Heap used per V8 heap space, sampled right after the most recent " +
        "major GC. Says which space a rising floor is in.",
    },
  )
  const contexts = meter.createObservableGauge("ol.v8js.contexts", {
    unit: "{context}",
    description:
      "V8 native contexts (main realm, vm contexts, jsdom windows); " +
      "state=detached counts disposed contexts still referenced.",
  })
  const globalHandles = meter.createObservableGauge(
    "ol.v8js.global_handles.used",
    {
      unit: "By",
      description:
        "Memory used by V8 global (persistent) handles, which native code " +
        "uses to hold JS objects.",
    },
  )
  const gcDuration = meter.createHistogram("v8js.gc.duration", {
    unit: "s",
    description: "Garbage collection duration.",
    advice: { explicitBucketBoundaries: GC_DURATION_BUCKETS_SECONDS },
  })

  let lastHeapUsedAfterMajorGc: number | undefined
  let lastSpacesAfterMajorGc: v8.HeapSpaceInfo[] = []

  meter.addBatchObservableCallback(
    (result) => {
      const memory = process.memoryUsage()
      const heap = v8.getHeapStatistics()

      result.observe(rss, memory.rss)
      result.observe(external, memory.external)
      result.observe(arrayBuffers, memory.arrayBuffers)
      result.observe(heapLimit, heap.heap_size_limit)
      result.observe(malloced, heap.malloced_memory)
      result.observe(globalHandles, heap.used_global_handles_size)
      result.observe(contexts, heap.number_of_native_contexts, {
        "v8js.context.state": "native",
      })
      result.observe(contexts, heap.number_of_detached_contexts, {
        "v8js.context.state": "detached",
      })
      if (lastHeapUsedAfterMajorGc !== undefined) {
        result.observe(heapAfterGc, lastHeapUsedAfterMajorGc)
      }
      for (const space of lastSpacesAfterMajorGc) {
        result.observe(heapSpaceAfterGc, space.space_used_size, {
          "v8js.heap.space.name": space.space_name,
        })
      }

      for (const space of v8.getHeapSpaceStatistics()) {
        const attributes: Attributes = {
          "v8js.heap.space.name": space.space_name,
        }
        result.observe(heapUsed, space.space_used_size, attributes)
        result.observe(heapSpaceSize, space.space_size, attributes)
        result.observe(
          heapSpaceAvailable,
          space.space_available_size,
          attributes,
        )
        result.observe(heapSpacePhysical, space.physical_space_size, attributes)
      }
    },
    [
      rss,
      external,
      arrayBuffers,
      heapLimit,
      malloced,
      globalHandles,
      contexts,
      heapAfterGc,
      heapSpaceAfterGc,
      heapUsed,
      heapSpaceSize,
      heapSpaceAvailable,
      heapSpacePhysical,
    ],
  )

  // GC entries are delivered in a batch shortly after the GC, not inside it.
  // Between the two, new allocations land in new_space, which a major GC has
  // just emptied, so the reading overstates what survived by at most one young
  // generation (tens of MiB). Good enough for a floor measured in hundreds.
  const gcObserver = new PerformanceObserver((list) => {
    let sawMajor = false
    for (const entry of list.getEntries()) {
      // Node's gc entries carry detail.kind; the DOM lib's PerformanceEntry
      // type, which this project also loads, has no detail field.
      const { detail } = entry as { detail?: { kind?: number } }
      const kind = detail?.kind
      const gcType = (kind !== undefined && GC_TYPES[kind]) || "unknown"
      gcDuration.record(entry.duration / 1000, { "v8js.gc.type": gcType })
      if (gcType === "major") sawMajor = true
    }
    if (sawMajor) {
      lastHeapUsedAfterMajorGc = v8.getHeapStatistics().used_heap_size
      lastSpacesAfterMajorGc = v8.getHeapSpaceStatistics()
    }
  })
  gcObserver.observe({ entryTypes: ["gc"] })

  return () => gcObserver.disconnect()
}

/**
 * The traces resource plus service.instance.id.
 *
 * Every pod reports the same service.name, so without an instance id two pods'
 * cumulative series land on the same Prometheus series and corrupt each other.
 * Grafana Cloud maps service.instance.id to the `instance` label. The pod name
 * (the container's hostname) is unique per pod and readable on a dashboard;
 * OTEL_RESOURCE_ATTRIBUTES still wins if it sets one.
 */
export function buildMetricsResource(): Resource {
  return resourceFromAttributes({
    "service.instance.id": hostname(),
  }).merge(buildResource())
}

/** The largest delay setInterval honours; anything above it fires every 1ms. */
const MAX_TIMER_MS = 2 ** 31 - 1

/**
 * A whole number of milliseconds, or `fallback`.
 *
 * Strict on purpose: parseInt would read "60s" as 60 and "1e4" as 1, and an
 * export every few milliseconds from every pod is worse than the default.
 */
function parsePositiveInt(value: string | undefined, fallback: number): number {
  const trimmed = value?.trim() ?? ""
  if (!/^\d+$/.test(trimmed)) return fallback
  const parsed = Number(trimmed)
  return parsed > 0 && parsed <= MAX_TIMER_MS ? parsed : fallback
}

/**
 * Export interval and timeout from the spec's env vars.
 *
 * The reader throws at construction when the timeout exceeds the interval, so
 * an interval set below the 30s default timeout clamps the timeout instead of
 * taking metrics (and, being in instrumentation, startup) down with it.
 */
export function exportTiming(
  env: Readonly<Record<string, string | undefined>> = process.env,
): { exportIntervalMillis: number; exportTimeoutMillis: number } {
  const exportIntervalMillis = parsePositiveInt(
    env.OTEL_METRIC_EXPORT_INTERVAL,
    DEFAULT_EXPORT_INTERVAL_MS,
  )
  const exportTimeoutMillis = Math.min(
    parsePositiveInt(env.OTEL_METRIC_EXPORT_TIMEOUT, DEFAULT_EXPORT_TIMEOUT_MS),
    exportIntervalMillis,
  )
  return { exportIntervalMillis, exportTimeoutMillis }
}

/**
 * Pick the metric exporter from the environment.
 *
 * OTEL_METRICS_EXPORTER=none turns metrics off and =console prints them for
 * local testing; both win over an OTLP endpoint. Otherwise metrics go over
 * OTLP when OTEL_EXPORTER_OTLP_ENDPOINT or OTEL_EXPORTER_OTLP_METRICS_ENDPOINT
 * is set (the exporter appends /v1/metrics to the former), and are off when
 * neither is.
 */
export function buildMetricExporter(
  env: Readonly<Record<string, string | undefined>> = process.env,
): PushMetricExporter | undefined {
  const selected = env.OTEL_METRICS_EXPORTER?.trim().toLowerCase()
  if (selected === "none") return undefined
  if (selected === "console") return new ConsoleMetricExporter()
  if (hasOtlpMetricsEndpointConfig(env)) return new OTLPMetricExporter()
  return undefined
}

declare global {
  // eslint-disable-next-line no-var
  var __NEXT_RUNTIME_METRICS_PROVIDER__: MeterProvider | undefined
}

/**
 * Start exporting runtime metrics, once per process.
 *
 * Returns the provider, or undefined when no exporter is configured or this
 * is `next build` (whose workers also load instrumentation, and have no
 * runtime worth measuring).
 *
 * Guarded by a globalThis flag for the same reason as the request logger in
 * instrumentation-node.ts: instrumentation can be evaluated more than once,
 * and a second provider would double every series and every GC observer.
 */
export function installRuntimeMetrics(): MeterProvider | undefined {
  if (process.env.NEXT_PHASE === PHASE_PRODUCTION_BUILD) return undefined
  if (globalThis.__NEXT_RUNTIME_METRICS_PROVIDER__) {
    return globalThis.__NEXT_RUNTIME_METRICS_PROVIDER__
  }
  const exporter = buildMetricExporter()
  if (!exporter) return undefined

  const provider = new MeterProvider({
    resource: buildMetricsResource(),
    readers: [
      new PeriodicExportingMetricReader({ exporter, ...exportTiming() }),
    ],
  })
  metrics.setGlobalMeterProvider(provider)
  registerRuntimeMetrics(provider.getMeter(METER_NAME))
  globalThis.__NEXT_RUNTIME_METRICS_PROVIDER__ = provider
  return provider
}
