import { ChannelTypeEnum } from "api/v0"
import {
  SEARCH_CERTIFICATE,
  SEARCH_FREE_COURSE,
  SEARCH_LEARNING_MATERIAL,
  makeChannelViewPath,
} from "@/common/urls"

/**
 * For links whose destination isn't decided yet ("AskTIM"). They render, but
 * go nowhere.
 */
export const PLACEHOLDER_HREF = "#"

/** "Our commitment", on the OCW strip: OpenCourseWare's unit page. */
export const OCW_UNIT_HREF = makeChannelViewPath(ChannelTypeEnum.Unit, "ocw")

/** "Explore": free learning materials. The header links here too. */
export const EXPLORE_HREF = SEARCH_LEARNING_MATERIAL
/** "Learn": free courses. */
export const LEARN_HREF = SEARCH_FREE_COURSE
/** "Earn": certificates and credentials. */
export const EARN_HREF = SEARCH_CERTIFICATE
