import { querifiedSearchUrl } from "@/common/urls"

/** Free courses: what the hero's search and topic pills search within. */
export const FREE_COURSE_PARAMS = {
  resource_type_group: "course",
  free: "true",
}

export const freeCoursesOnTopic = (topic: string) =>
  querifiedSearchUrl({ ...FREE_COURSE_PARAMS, topic })

/** OpenCourseWare: open materials that need no account. */
export const SELF_STUDY_COURSES = querifiedSearchUrl({
  resource_type_group: "course",
  platform: "ocw",
})

/**
 * Free courses that need an account. By platform, not offeror, so the OCW
 * courses hosted on the Open Learning Library are counted here.
 */
export const ONLINE_COURSES = querifiedSearchUrl([
  ["resource_type_group", "course"],
  ["free", "true"],
  ["platform", "mitxonline"],
  ["platform", "oll"],
])
