"use client"

import React from "react"
import { Container, styled } from "ol-components"
import SearchBox from "@/page-components/SearchBox/SearchBox"
import AskTimLink from "@/page-components/AiChat/AskTimLink"
import { HeroLead, HeroTitle } from "@/page-components/HeroText/HeroText"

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

const SearchGroup = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

/** Indented from the search box, and no wider than its label. */
const AskTim = styled(AskTimLink)({
  alignSelf: "flex-start",
  padding: "4px 12px",
})

/** The top of the Explore page: its title, and search across MIT Learn. */
const ExploreBanner: React.FC = () => (
  <Container>
    <Top>
      <TitleBlock>
        <Eyebrow>Explore</Eyebrow>
        <HeroTitle>
          Follow your <Underlined>curiosity</Underlined>
        </HeroTitle>
      </TitleBlock>
      <SearchBlock>
        <HeroLead>
          Explore MIT teaching and research through videos, readings, podcasts,
          and more.
        </HeroLead>
        <SearchGroup>
          <SearchBox placeholder="What are you curious about?" />
          <AskTim />
        </SearchGroup>
      </SearchBlock>
    </Top>
  </Container>
)

export default ExploreBanner
