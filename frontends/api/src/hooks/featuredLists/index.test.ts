import { renderHook, waitFor } from "@testing-library/react"

import { setupReactQueryTest } from "../test-utils"
import { setMockResponse, urls, makeRequest } from "../../test-utils"
import { useFeaturedLists } from "./index"

describe("useFeaturedLists", () => {
  it("Calls the correct API", async () => {
    const params = { slug: ["learn", "earn"] }
    const data = {
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          slug: "learn",
          resource_list_id: 4,
          title: "Featured",
          description: "",
          resource_ids: [7, 3],
        },
      ],
    }
    const url = urls.featuredLists.list(params)

    const { wrapper } = setupReactQueryTest()
    setMockResponse.get(url, data)
    const { result } = renderHook(() => useFeaturedLists(params), { wrapper })

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(makeRequest).toHaveBeenCalledWith(
      expect.objectContaining({ method: "get", url }),
    )
    expect(result.current.data).toEqual(data)
  })
})
