import type { AppPageProps } from "@/common/searchParams"
import React from "react"
import { HydrationBoundary, dehydrate } from "@tanstack/react-query"
import { productPageMetadata } from "@/app-pages/ProductPages/productPageMetadata"
import CoursePage from "@/app-pages/ProductPages/CoursePage"
import { notFound } from "next/navigation"
import { pagesQueries } from "api/mitxonline-hooks/pages"
import { coursesQueries } from "api/mitxonline-hooks/courses"
import { getQueryClient } from "@/app/getQueryClient"
import { getOutlineCoursewareId } from "@/app-pages/ProductPages/util"

export const generateMetadata = async (
  props: AppPageProps<"/courses/[readable_id]">,
) => {
  const params = await props.params
  const readableId = decodeURIComponent(params.readable_id)

  return productPageMetadata({
    productsQuery: coursesQueries.coursesList({
      readable_id: readableId,
      live: true,
    }),
    wagtailPagesQuery: pagesQueries.coursePages(readableId),
  })
}

const Page: React.FC<AppPageProps<"/courses/[readable_id]">> = async (
  props,
) => {
  const params = await props.params
  const readableId = decodeURIComponent(params.readable_id)

  const queryClient = getQueryClient()

  /**
   * queryClient.fetchQueryOr404 cannot be used here as the Wagtail Pages and
   * MITxOnline Courses API are list endpoints that also 200 with empty results.
   */
  const [coursePages, courses] = await Promise.all([
    queryClient.fetchQuery(pagesQueries.coursePages(readableId)),
    queryClient.fetchQuery(
      coursesQueries.coursesList({ readable_id: readableId, live: true }),
    ),
  ])

  if (coursePages.items.length === 0 || courses.results.length === 0) {
    notFound()
  }

  const [course] = courses.results
  const [coursePage] = coursePages.items
  const outlineCoursewareId = coursePage.show_course_outline
    ? getOutlineCoursewareId(course)
    : undefined

  if (outlineCoursewareId) {
    await queryClient.prefetchQuery(
      coursesQueries.courseOutline(outlineCoursewareId),
    )
  }

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <CoursePage readableId={readableId} />
    </HydrationBoundary>
  )
}

export default Page
