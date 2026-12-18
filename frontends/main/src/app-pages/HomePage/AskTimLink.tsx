import React from "react"
import { LinkAdapter, styled } from "ol-components"
import { RiSparkling2Line } from "@remixicon/react"
import { RECOMMENDER_QUERY_PARAM } from "@/common/urls"
import { analytics } from "@/common/analytics"

const StyledLink = styled(LinkAdapter)(({ theme }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  padding: "4px 0",
  color: theme.custom.colors.darkGray2,
  textDecoration: "none",
  fontFamily: theme.typography.fontFamily,
  fontWeight: theme.typography.fontWeightRegular,
  fontSize: theme.typography.pxToRem(16),
  lineHeight: theme.typography.pxToRem(18),
  strong: { fontWeight: theme.typography.fontWeightBold },
  svg: {
    flexShrink: 0,
    width: "24px",
    height: "24px",
    fill: theme.custom.colors.lightRed,
  },
  "&:hover": { color: theme.custom.colors.red },
}))

/**
 * As the legacy page's AskTIM button: the param opens the recommendation
 * bot's drawer, which the page renders.
 */
const ASK_TIM_HREF = `?${RECOMMENDER_QUERY_PARAM}`

/** "AskTIM", in the heroes. The page must render `AiRecommendationBotDrawer`. */
const AskTimLink: React.FC<{ className?: string }> = ({ className }) => (
  <StyledLink
    href={ASK_TIM_HREF}
    pushUrl={ASK_TIM_HREF}
    className={className}
    onClick={() => analytics.askTimClicked({ type: "recommendation_bot" })}
  >
    <RiSparkling2Line aria-hidden />
    <span>
      Ask<strong>TIM</strong>
    </span>
  </StyledLink>
)

export default AskTimLink
