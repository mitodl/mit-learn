import {
  SEARCH_CERTIFICATE,
  SEARCH_FREE_COURSE,
  SEARCH_LEARNING_MATERIAL,
  programPageView,
} from "@/common/urls"

/**
 * For links whose destination isn't decided yet ("AskTIM", "Our
 * commitment"). They render, but go nowhere.
 */
export const PLACEHOLDER_HREF = "#"

/** "Explore": free learning materials. The header links here too. */
export const EXPLORE_HREF = SEARCH_LEARNING_MATERIAL
/** "Learn": free courses. */
export const LEARN_HREF = SEARCH_FREE_COURSE
/** "Earn": certificates and credentials. */
export const EARN_HREF = SEARCH_CERTIFICATE

/** The Universal AI program, featured under "Universal Learning". */
export const UNIVERSAL_AI_HREF = programPageView({
  readable_id: "program-v1:UAI+B2C",
  display_mode: null,
})
