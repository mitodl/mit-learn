import { metrics } from "@opentelemetry/api"
import { OTLPMetricExporter } from "@opentelemetry/exporter-metrics-otlp-http"
import {
  ConsoleMetricExporter,
  DataPointType,
  MeterProvider,
  MetricReader,
} from "@opentelemetry/sdk-metrics"
import type { MetricData } from "@opentelemetry/sdk-metrics"
import { PHASE_PRODUCTION_BUILD } from "next/constants"
import { hostname } from "node:os"
import v8 from "node:v8"
import { runInNewContext } from "node:vm"
import {
  GC_DURATION_BUCKETS_SECONDS,
  buildMetricExporter,
  buildMetricsResource,
  exportTiming,
  installRuntimeMetrics,
  registerRuntimeMetrics,
} from "./runtime-metrics"

class TestReader extends MetricReader {
  protected async onForceFlush(): Promise<void> {}
  protected async onShutdown(): Promise<void> {}
}

async function collectByName(
  reader: MetricReader,
): Promise<Map<string, MetricData>> {
  const { resourceMetrics } = await reader.collect()
  const byName = new Map<string, MetricData>()
  for (const scope of resourceMetrics.scopeMetrics) {
    for (const metric of scope.metrics) {
      byName.set(metric.descriptor.name, metric)
    }
  }
  return byName
}

/** --expose-gc at runtime: the flag only takes effect in a new context. */
function getGc(): () => void {
  v8.setFlagsFromString("--expose-gc")
  return runInNewContext("gc") as () => void
}

describe("registerRuntimeMetrics", () => {
  let provider: MeterProvider, reader: TestReader, stop: () => void

  beforeEach(() => {
    reader = new TestReader()
    provider = new MeterProvider({ readers: [reader] })
    stop = registerRuntimeMetrics(provider.getMeter("test"))
  })

  afterEach(async () => {
    stop()
    await provider.shutdown()
  })

  it("reports the process and V8 memory gauges", async () => {
    const byName = await collectByName(reader)

    for (const name of [
      "process.memory.usage",
      "ol.nodejs.memory.external",
      "ol.nodejs.memory.array_buffers",
      "ol.v8js.memory.heap.limit",
      "ol.v8js.memory.malloced",
      "ol.v8js.global_handles.used",
    ]) {
      const metric = byName.get(name)
      expect(metric?.descriptor.unit).toBe("By")
      expect(metric?.dataPoints).toHaveLength(1)
      expect(metric?.dataPoints[0].value).toBeGreaterThanOrEqual(0)
    }
    expect(
      byName.get("process.memory.usage")?.dataPoints[0].value,
    ).toBeGreaterThan(0)
  })

  it("reports every V8 heap space, tagged with its semconv attribute", async () => {
    const spaces = v8.getHeapSpaceStatistics().map((s) => s.space_name)
    const byName = await collectByName(reader)

    for (const name of [
      "v8js.memory.heap.used",
      "v8js.memory.heap.space.size",
      "v8js.memory.heap.space.available_size",
      "v8js.memory.heap.space.physical_size",
    ]) {
      const reported = byName
        .get(name)
        ?.dataPoints.map((p) => p.attributes["v8js.heap.space.name"])
      expect(reported).toEqual(expect.arrayContaining(spaces))
      expect(reported).toContain("old_space")
    }
  })

  it("counts native and detached V8 contexts separately", async () => {
    const points = (await collectByName(reader)).get(
      "ol.v8js.contexts",
    )?.dataPoints
    const byState = Object.fromEntries(
      (points ?? []).map((p) => [p.attributes["v8js.context.state"], p.value]),
    )

    expect(byState.native).toBeGreaterThanOrEqual(1)
    expect(byState.detached).toBeGreaterThanOrEqual(0)
  })

  it("records GC duration and the heap floor only once a major GC has run", async () => {
    const before = await collectByName(reader)
    expect(before.has("ol.v8js.memory.heap.used_after_gc")).toBe(false)

    getGc()()

    // GC performance entries are delivered asynchronously after the GC.
    let after = await collectByName(reader)
    for (
      let i = 0;
      i < 50 && !after.has("ol.v8js.memory.heap.used_after_gc");
      i++
    ) {
      await new Promise((resolve) => setTimeout(resolve, 20))
      after = await collectByName(reader)
    }

    const floor = after.get("ol.v8js.memory.heap.used_after_gc")
    expect(floor?.dataPoints[0].value).toBeGreaterThan(0)
    const spaceFloors = after.get("ol.v8js.memory.heap.space.used_after_gc")
    expect(
      spaceFloors?.dataPoints.map((p) => p.attributes["v8js.heap.space.name"]),
    ).toContain("old_space")

    const gc = after.get("v8js.gc.duration")
    expect(gc?.dataPointType).toBe(DataPointType.HISTOGRAM)
    expect(gc?.descriptor.unit).toBe("s")
    expect(gc?.dataPoints.map((p) => p.attributes["v8js.gc.type"])).toContain(
      "major",
    )
    const major = gc?.dataPoints.find(
      (p) => p.attributes["v8js.gc.type"] === "major",
    )
    expect(
      (major?.value as { buckets: { boundaries: number[] } }).buckets
        .boundaries,
    ).toEqual(GC_DURATION_BUCKETS_SECONDS)
  })
})

describe("buildMetricsResource", () => {
  const originalEnv = process.env

  beforeEach(() => {
    process.env = { ...originalEnv }
    delete process.env.OTEL_RESOURCE_ATTRIBUTES
  })

  afterEach(() => {
    process.env = originalEnv
  })

  it("sets service.instance.id to the pod's hostname", () => {
    process.env.OTEL_SERVICE_NAME = "learn-nextjs"

    const { attributes } = buildMetricsResource()

    expect(attributes["service.instance.id"]).toBe(hostname())
    expect(attributes["service.name"]).toBe("learn-nextjs")
  })

  it("lets OTEL_RESOURCE_ATTRIBUTES override service.instance.id", () => {
    process.env.OTEL_RESOURCE_ATTRIBUTES = "service.instance.id=from-env"

    expect(buildMetricsResource().attributes["service.instance.id"]).toBe(
      "from-env",
    )
  })
})

describe("buildMetricExporter", () => {
  const OTLP = { OTEL_EXPORTER_OTLP_ENDPOINT: "http://alloy:4318" }

  it("exports over OTLP when an endpoint is configured", () => {
    expect(buildMetricExporter(OTLP)).toBeInstanceOf(OTLPMetricExporter)
  })

  it("is off when no endpoint is configured", () => {
    expect(buildMetricExporter({})).toBeUndefined()
  })

  it("lets OTEL_METRICS_EXPORTER=none turn metrics off despite an endpoint", () => {
    expect(
      buildMetricExporter({ ...OTLP, OTEL_METRICS_EXPORTER: "none" }),
    ).toBeUndefined()
  })

  it("prints to the console with OTEL_METRICS_EXPORTER=console", () => {
    expect(
      buildMetricExporter({ ...OTLP, OTEL_METRICS_EXPORTER: "console" }),
    ).toBeInstanceOf(ConsoleMetricExporter)
  })
})

describe("exportTiming", () => {
  it("defaults to the spec's 60s interval and 30s timeout", () => {
    expect(exportTiming({})).toEqual({
      exportIntervalMillis: 60_000,
      exportTimeoutMillis: 30_000,
    })
  })

  it("clamps the timeout to a shorter interval instead of throwing", () => {
    expect(exportTiming({ OTEL_METRIC_EXPORT_INTERVAL: "10000" })).toEqual({
      exportIntervalMillis: 10_000,
      exportTimeoutMillis: 10_000,
    })
  })

  it("ignores values that are not positive integers", () => {
    expect(
      exportTiming({
        OTEL_METRIC_EXPORT_INTERVAL: "soon",
        OTEL_METRIC_EXPORT_TIMEOUT: "-5",
      }),
    ).toEqual({ exportIntervalMillis: 60_000, exportTimeoutMillis: 30_000 })
  })

  it.each(["60s", "1e4", "10.5", "2147483648"])(
    "falls back on %s rather than reading a prefix or overflowing setInterval",
    (value) => {
      expect(
        exportTiming({ OTEL_METRIC_EXPORT_INTERVAL: value })
          .exportIntervalMillis,
      ).toBe(60_000)
    },
  )
})

describe("installRuntimeMetrics", () => {
  const originalEnv = process.env

  beforeEach(() => {
    process.env = { ...originalEnv }
    delete process.env.OTEL_EXPORTER_OTLP_ENDPOINT
    delete process.env.OTEL_EXPORTER_OTLP_METRICS_ENDPOINT
    delete process.env.NEXT_PHASE
    process.env.OTEL_METRICS_EXPORTER = "console"
    // shutdown() flushes once through ConsoleMetricExporter, which
    // console.dir()s every metric into the test output.
    jest.spyOn(console, "dir").mockImplementation(() => {})
  })

  afterEach(async () => {
    await globalThis.__NEXT_RUNTIME_METRICS_PROVIDER__?.shutdown()
    globalThis.__NEXT_RUNTIME_METRICS_PROVIDER__ = undefined
    metrics.disable()
    jest.restoreAllMocks()
    process.env = originalEnv
  })

  it("does nothing during next build", () => {
    process.env.NEXT_PHASE = PHASE_PRODUCTION_BUILD

    expect(installRuntimeMetrics()).toBeUndefined()
  })

  it("does nothing without an exporter", () => {
    delete process.env.OTEL_METRICS_EXPORTER

    expect(installRuntimeMetrics()).toBeUndefined()
  })

  it("installs one global provider, however often it is called", () => {
    const first = installRuntimeMetrics()

    expect(first).toBeInstanceOf(MeterProvider)
    expect(installRuntimeMetrics()).toBe(first)
  })
})
