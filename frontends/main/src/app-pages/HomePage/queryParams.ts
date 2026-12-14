import { NewsEventsListFeedTypeEnum } from "api/hooks/newsEvents"
import type {
  LearningpathsApiLearningpathsItemsListRequest as ItemsListRequest,
  TopicsApiTopicsListRequest,
} from "api"
import type {
  NewsEventsApiNewsEventsListRequest,
  TestimonialsApiTestimonialsListRequest,
} from "api/v0"
import { env } from "@/env"

/**
 * Query params for the homepage's sections, shared with the route so the
 * server prefetches exactly the queries the sections read. A param written
 * out separately in the route and a section drifts, and the section then
 * fetches again in the browser.
 */

export const TOP_LEVEL_TOPICS_PARAMS: TopicsApiTopicsListRequest = {
  is_toplevel: true,
}

export const TESTIMONIALS_PARAMS: TestimonialsApiTestimonialsListRequest = {
  position: 1,
}

/** The News & Events section renders nothing until both feeds have loaded. */
export const NEWS_PARAMS: NewsEventsApiNewsEventsListRequest = {
  feed_type: [NewsEventsListFeedTypeEnum.News],
  limit: 6,
  sortby: "-news_date",
}

export const EVENTS_PARAMS: NewsEventsApiNewsEventsListRequest = {
  feed_type: [NewsEventsListFeedTypeEnum.Events],
  limit: 6,
  sortby: "event_date",
}

/**
 * Enough of the learning path's items for all three pathway cards, with room
 * to spare. Editors pick the items by hand; the cards sort them by kind.
 */
export const FEATURED_ITEMS_LIMIT = 24

/**
 * The pathway cards' items: the first page of the learning path in
 * `NEXT_PUBLIC_HOME_FEATURED_LIST_LEARNINGPATH_ID`, or null without one.
 */
export const featuredItemsParams = (): ItemsListRequest | null => {
  const id = Number(env("NEXT_PUBLIC_HOME_FEATURED_LIST_LEARNINGPATH_ID"))
  return Number.isFinite(id) && id > 0
    ? { learning_resource_id: id, limit: FEATURED_ITEMS_LIMIT }
    : null
}
