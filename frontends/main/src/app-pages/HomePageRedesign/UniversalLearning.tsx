import React from "react"
import { styled } from "ol-components"
import { RiCheckLine } from "@remixicon/react"
import CtaLink from "./CtaLink"
import { UNIVERSAL_AI_HREF } from "./links"

/**
 * Universal Learning, with Universal AI featured beside it. The home page's
 * own block, separate from the `universal-ai` announcement card; its copy is
 * fixed for now.
 */
const Wrapper = styled.section(({ theme }) => ({
  display: "flex",
  gap: "72px",
  paddingTop: "48px",
  [theme.breakpoints.down("lg")]: {
    gap: "40px",
  },
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    gap: "24px",
  },
}))

const Intro = styled.div(({ theme }) => ({
  flexShrink: 0,
  width: "576px",
  display: "flex",
  flexDirection: "column",
  gap: "12px",
  [theme.breakpoints.down("lg")]: {
    width: "45%",
  },
  [theme.breakpoints.down("md")]: {
    width: "auto",
  },
}))

const Rule = styled.span(({ theme }) => ({
  display: "block",
  width: "107px",
  height: "2px",
  backgroundColor: theme.custom.colors.red,
}))

const Title = styled.h2(({ theme }) => ({
  ...theme.typography.h4,
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const Text = styled.p(({ theme }) => ({
  ...theme.typography.body1Loose,
  color: theme.custom.colors.black,
  margin: 0,
}))

/** At the bottom of the column, level with the card's bottom. */
const Points = styled.ul({
  listStyle: "none",
  margin: "auto 0 0",
  padding: "12px 0 0",
  display: "flex",
  flexWrap: "wrap",
  gap: "16px",
})

const Point = styled.li(({ theme }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  padding: "8px 16px 8px 12px",
  border: `0.5px solid ${theme.custom.colors.silverGrayLight}`,
  borderRadius: "100px",
  ...theme.typography.subtitle3,
  color: theme.custom.colors.darkGray1,
  svg: {
    width: "12px",
    height: "12px",
    color: theme.custom.colors.red,
  },
}))

const FeaturedCard = styled.div(({ theme }) => ({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  justifyContent: "center",
  gap: "4px",
  padding: "32px",
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "8px",
  [theme.breakpoints.down("sm")]: {
    padding: "24px",
  },
}))

const Eyebrow = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.mitRed,
  margin: 0,
}))

const FeaturedText = styled.div({
  display: "flex",
  flexDirection: "column",
  alignItems: "flex-start",
  gap: "16px",
})

const FeaturedTitle = styled.h3(({ theme }) => ({
  ...theme.typography.h5,
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const FeaturedDetails = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const POINTS = [
  "Short, approachable pieces",
  "No experience required",
  "Made for everyone",
]

const UniversalLearning: React.FC = () => (
  <Wrapper aria-labelledby="universal-learning-title">
    <Intro>
      <Rule aria-hidden />
      <Title id="universal-learning-title">Universal Learning</Title>
      <Text>
        Universal Learning brings MIT knowledge to a broader audience through
        courses designed for learners without extensive prior preparation and
        professionals seeking practical, affordable education.
      </Text>
      <Points>
        {POINTS.map((point) => (
          <Point key={point}>
            <RiCheckLine aria-hidden />
            {point}
          </Point>
        ))}
      </Points>
    </Intro>
    <FeaturedCard>
      <Eyebrow>FEATURED · UNIVERSAL AI</Eyebrow>
      <FeaturedText>
        <FeaturedTitle>
          AI fundamentals, no technical background required
        </FeaturedTitle>
        <FeaturedDetails>
          14 courses · 15–20 weeks · Online · $899, or $100–$300 a module ·
          Certificate of completion
        </FeaturedDetails>
        <CtaLink href={UNIVERSAL_AI_HREF}>Discover Universal Learning</CtaLink>
      </FeaturedText>
    </FeaturedCard>
  </Wrapper>
)

export default UniversalLearning
