import React from "react"
import { useMutation, useQuery } from "@tanstack/react-query"
import {
  act,
  expectErrorToast,
  renderWithProviders,
  setupLocationMock,
  screen,
  user,
  waitFor,
} from "@/test-utils"
import { setMockResponse, urls, factories, makeRequest } from "api/test-utils"
import { useUserMe, userQueries } from "api/hooks/user"
import { GENERIC_ERROR_MESSAGE } from "@/app/getQueryClient"
import { ReloadOnUserChange } from "@/page-components/ReloadOnUserChange/ReloadOnUserChange"

const ME = urls.userMe.get()
const signedIn = factories.user.user()
const anonymous = { is_authenticated: false }

const Page = ({ status }: { status: number }) => {
  const me = useUserMe()
  const refuse = () => Promise.reject({ response: { status } })
  const query = useQuery({
    queryKey: ["refused"],
    queryFn: refuse,
    enabled: false,
    throwOnError: false,
    retry: false,
  })
  const mutation = useMutation({ mutationFn: refuse })
  return (
    <>
      <ReloadOnUserChange />
      {me.data ? <div>User loaded</div> : null}
      <button onClick={() => query.refetch()}>Query</button>
      {query.isError ? <div>Query failed</div> : null}
      <button onClick={() => mutation.mutate()}>Mutate</button>
    </>
  )
}

const renderPage = async ({ me, status }: { me: unknown; status: number }) => {
  setMockResponse.get(ME, me)
  const view = renderWithProviders(<Page status={status} />)
  await screen.findByText("User loaded")
  return view
}

const failQuery = async () => {
  await user.click(screen.getByRole("button", { name: "Query" }))
  await screen.findByText("Query failed")
}

const countUserRequests = () =>
  makeRequest.mock.calls.filter(([{ url }]) => url === ME).length

describe("rechecking the user when an API refuses a query", () => {
  setupLocationMock()

  test.each([{ status: 401 }, { status: 403 }])(
    "$status reloads the page if the session has ended",
    async ({ status }) => {
      await renderPage({ me: signedIn, status })
      setMockResponse.get(ME, anonymous)

      await failQuery()

      await waitFor(() => {
        expect(window.location.reload).toHaveBeenCalledTimes(1)
      })
    },
  )

  test("does not reload if the user is still signed in", async () => {
    await renderPage({ me: signedIn, status: 403 })

    await failQuery()

    await waitFor(() => expect(countUserRequests()).toBe(2))
    expect(window.location.reload).not.toHaveBeenCalled()
  })

  test.each([
    { me: anonymous, status: 401, why: "the user is anonymous" },
    { me: signedIn, status: 500, why: "the error is not a refusal" },
  ])("does not recheck if $why", async ({ me, status }) => {
    await renderPage({ me, status })

    await failQuery()

    expect(countUserRequests()).toBe(1)
  })

  test("does not recheck for a mutation, whose input a reload would discard", async () => {
    await renderPage({ me: signedIn, status: 401 })

    await user.click(screen.getByRole("button", { name: "Mutate" }))
    await expectErrorToast(GENERIC_ERROR_MESSAGE)

    expect(countUserRequests()).toBe(1)
  })

  test("does not recheck because the recheck itself was refused", async () => {
    const { queryClient } = await renderPage({ me: signedIn, status: 401 })
    setMockResponse.get(ME, null, { code: 403 })

    await act(() =>
      queryClient.prefetchQuery({ ...userQueries.me(), staleTime: 0 }),
    )

    expect(countUserRequests()).toBe(2)
  })
})
