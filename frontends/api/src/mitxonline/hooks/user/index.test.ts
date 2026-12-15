import { act, renderHook, waitFor } from "@testing-library/react"
import { useQuery } from "@tanstack/react-query"
import { setupReactQueryTest } from "../../../hooks/test-utils"
import { setMockResponse } from "../../../test-utils"
import { factories, urls } from "../../test-utils"
import { mitxUserQueries, useUpdateUserMutation } from "./index"

describe("useUpdateUserMutation", () => {
  test("resolves once the saved profile is the cached one", async () => {
    const before = factories.user.user()
    const saved = factories.user.user()
    let saving = false
    // A slow refetch, so a save that resolved before it would leave `before`
    // cached.
    setMockResponse.get(urls.userMe.get(), () =>
      saving
        ? new Promise((resolve) => setTimeout(() => resolve(saved), 50))
        : before,
    )
    setMockResponse.patch(urls.userMe.get(), () => {
      saving = true
      return saved
    })
    const { wrapper, queryClient } = setupReactQueryTest()
    const { result } = renderHook(
      () => ({
        me: useQuery(mitxUserQueries.me()),
        update: useUpdateUserMutation(),
      }),
      { wrapper },
    )
    await waitFor(() => expect(result.current.me.data).toEqual(before))

    await act(() =>
      result.current.update.mutateAsync({ PatchedUserRequest: {} }),
    )

    expect(queryClient.getQueryData(mitxUserQueries.me().queryKey)).toEqual(
      saved,
    )
  })
})
