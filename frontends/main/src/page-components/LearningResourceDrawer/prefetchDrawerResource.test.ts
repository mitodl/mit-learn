import { QueryClient } from "@tanstack/react-query"
import { factories, makeRequest, setMockResponse, urls } from "api/test-utils"
import { learningResourceQueries } from "api/hooks/learningResources"
import { prefetchDrawerResource } from "./prefetchDrawerResource"

const makeQueryClient = () =>
  new QueryClient({ defaultOptions: { queries: { retry: false } } })

test("prefetches the resource named by ?resource=", async () => {
  const resource = factories.learningResources.resource()
  setMockResponse.get(
    urls.learningResources.details({ id: resource.id }),
    resource,
  )
  const queryClient = makeQueryClient()

  await prefetchDrawerResource(
    queryClient,
    Promise.resolve({ resource: String(resource.id) }),
  )

  expect(
    queryClient.getQueryData(
      learningResourceQueries.detail(resource.id).queryKey,
    ),
  ).toEqual(resource)
})

test("prefetches nothing when ?resource= is not a resource id", async () => {
  const queryClient = makeQueryClient()

  await prefetchDrawerResource(
    queryClient,
    Promise.resolve({ resource: "12abc" }),
  )

  expect(makeRequest).not.toHaveBeenCalled()
  expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
})

test("resolves when the resource does not exist", async () => {
  setMockResponse.get(urls.learningResources.details({ id: 404 }), null, {
    code: 404,
  })
  const queryClient = makeQueryClient()

  await expect(
    prefetchDrawerResource(queryClient, Promise.resolve({ resource: "404" })),
  ).resolves.toBeUndefined()
})
