import axiosBase from "axios"
import { setMockResponse, requestsTo } from "./mockAxios"

const axios = axiosBase.create()

describe("requestsTo", () => {
  test("returns only the requests with the given method and URL, oldest first", async () => {
    setMockResponse.get("/things/", [])
    setMockResponse.post("/things/", {})
    setMockResponse.get("/other/", [])

    await axios.get("/things/")
    await axios.post("/things/", { n: 1 })
    await axios.get("/other/")
    await axios.post("/things/", { n: 2 })

    expect(requestsTo("post", "/things/")).toEqual([
      { method: "post", url: "/things/", body: { n: 1 } },
      { method: "post", url: "/things/", body: { n: 2 } },
    ])
    expect(requestsTo("get", "/things/")).toHaveLength(1)
    expect(requestsTo("delete", "/things/")).toEqual([])
  })

  test("matches regardless of the order of the URL's query parameters", async () => {
    setMockResponse.get("/things/?a=1&b=2", [])

    await axios.get("/things/?b=2&a=1")

    expect(requestsTo("get", "/things/?a=1&b=2")).toHaveLength(1)
    expect(requestsTo("get", "/things/?b=2&a=1")).toHaveLength(1)
  })
})
