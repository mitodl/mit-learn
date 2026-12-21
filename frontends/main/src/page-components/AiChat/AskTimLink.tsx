"use client"

import React from "react"
import Image from "next/image"
import { LinkAdapter, styled } from "ol-components"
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
  "&:hover": { color: theme.custom.colors.red },
}))

/** The param opens the recommendation bot's drawer. */
const ASK_TIM_HREF = `?${RECOMMENDER_QUERY_PARAM}`

/**
 * The redesign's "AskTIM" link, which opens the recommendation bot's drawer.
 * The page renders the drawer (AiRecommendationBotDrawer); pass a className
 * for the spacing the link's place needs.
 *
 * The legacy hero's AskTimDrawerButton is a different design, and renders the
 * drawer itself.
 */
const AskTimLink: React.FC<{ className?: string }> = ({ className }) => (
  <StyledLink
    href={ASK_TIM_HREF}
    pushUrl={ASK_TIM_HREF}
    onClick={() => analytics.askTimClicked({ type: "recommendation_bot" })}
    className={className}
  >
    <Image
      src="/images/home-redesign/ask-tim.svg"
      alt=""
      width={24}
      height={23}
    />
    <span>
      Ask<strong>TIM</strong>
    </span>
  </StyledLink>
)

export default AskTimLink
