import { NewsEventsListFeedTypeEnum } from "api/hooks/newsEvents"
import type { TopicsApiTopicsListRequest } from "api"
import type {
  NewsEventsApiNewsEventsListRequest,
  TestimonialsApiTestimonialsListRequest,
} from "api/v0"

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
