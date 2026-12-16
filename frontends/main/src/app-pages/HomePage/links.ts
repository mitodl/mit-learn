import { ChannelTypeEnum } from "api/v0"
import { makeChannelViewPath } from "@/common/urls"

/** "Our commitment", on the OCW strip: OpenCourseWare's unit page. */
export const OCW_UNIT_HREF = makeChannelViewPath(ChannelTypeEnum.Unit, "ocw")
