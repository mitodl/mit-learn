import {
  SEARCH_CERTIFICATE,
  SEARCH_FREE_COURSE,
  SEARCH_LEARNING_MATERIAL,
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
