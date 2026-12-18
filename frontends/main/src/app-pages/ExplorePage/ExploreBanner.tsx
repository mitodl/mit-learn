"use client"

import React from "react"
import Image from "next/image"
import { Container, LinkAdapter, styled } from "ol-components"
import { RECOMMENDER_QUERY_PARAM } from "@/common/urls"
import { analytics } from "@/common/analytics"
import SearchBox from "@/page-components/SearchBox/SearchBox"

/** Ends in a dark rule, which sets it apart from the featured row below. */
const Top = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "flex-start",
  gap: "24px",
  padding: "96px 0 80px",
  borderBottom: `2px solid ${theme.custom.colors.darkGray2}`,
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "stretch",
    gap: "32px",
    padding: "48px 0",
  },
  [theme.breakpoints.down("sm")]: {
    paddingTop: "32px",
  },
}))

const TitleBlock = styled.div(({ theme }) => ({
  flexShrink: 0,
  width: "560px",
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  [theme.breakpoints.down("lg")]: {
    width: "440px",
  },
  [theme.breakpoints.down("md")]: {
    width: "auto",
  },
}))

const Eyebrow = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  color: theme.custom.colors.red,
  margin: 0,
}))

const Title = styled.h1(({ theme }) => ({
  fontFamily: theme.typography.fontFamily,
  fontWeight: theme.typography.fontWeightBold,
  fontSize: theme.typography.pxToRem(88),
  lineHeight: theme.typography.pxToRem(84),
  letterSpacing: "-2.64px",
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("lg")]: {
    fontSize: theme.typography.pxToRem(72),
    lineHeight: theme.typography.pxToRem(70),
    letterSpacing: "-2px",
  },
  [theme.breakpoints.down("sm")]: {
    fontSize: theme.typography.pxToRem(40),
    lineHeight: theme.typography.pxToRem(40),
    letterSpacing: "normal",
  },
}))

/** The red line under "curiosity". */
const Underlined = styled.span(({ theme }) => ({
  display: "inline-block",
  borderBottom: `4px solid ${theme.custom.colors.brightRed}`,
}))

const SearchBlock = styled.div({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "32px",
})

const Lead = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  fontSize: theme.typography.pxToRem(18),
  lineHeight: theme.typography.pxToRem(26),
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const SearchGroup = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

const AskTimLink = styled(LinkAdapter)(({ theme }) => ({
  alignSelf: "flex-start",
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  padding: "4px 12px",
  color: theme.custom.colors.darkGray2,
  textDecoration: "none",
  fontFamily: theme.typography.fontFamily,
  fontWeight: theme.typography.fontWeightRegular,
  fontSize: theme.typography.pxToRem(16),
  lineHeight: theme.typography.pxToRem(18),
  strong: { fontWeight: theme.typography.fontWeightBold },
  "&:hover": { color: theme.custom.colors.red },
}))

/** The param opens the recommendation bot's drawer, which the page renders. */
const ASK_TIM_HREF = `?${RECOMMENDER_QUERY_PARAM}`

/** The top of the Explore page: its title, and search across MIT Learn. */
const ExploreBanner: React.FC = () => (
  <Container>
    <Top>
      <TitleBlock>
        <Eyebrow>Explore</Eyebrow>
        <Title>
          Follow your <Underlined>curiosity</Underlined>
        </Title>
      </TitleBlock>
      <SearchBlock>
        <Lead>
          Explore MIT teaching and research through videos, readings, podcasts,
          and more.
        </Lead>
        <SearchGroup>
          <SearchBox placeholder="What are you curious about?" />
          <AskTimLink
            href={ASK_TIM_HREF}
            pushUrl={ASK_TIM_HREF}
            onClick={() =>
              analytics.askTimClicked({ type: "recommendation_bot" })
            }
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
          </AskTimLink>
        </SearchGroup>
      </SearchBlock>
    </Top>
  </Container>
)

export default ExploreBanner
