import React from "react"
import { Container, styled } from "ol-components"
import { SummaryCard } from "@/page-components/SummaryCard/SummaryCard"
import type { SummaryCardContent } from "@/page-components/SummaryCard/SummaryCard"
import SectionHeader from "./SectionHeader"

const Section = styled.section(({ theme }) => ({
  padding: "96px 0",
  borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  [theme.breakpoints.down("md")]: {
    padding: "48px 0",
  },
}))

/** The title on the left, the games on the right, as Figma's 498 : 754. */
const Columns = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "minmax(0, 498fr) minmax(0, 754fr)",
  gap: "24px",
  alignItems: "start",
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
  },
}))

const Cards = styled.ul(({ theme }) => ({
  listStyle: "none",
  margin: 0,
  padding: 0,
  display: "grid",
  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
  gap: "24px",
  "> li > *": { height: "100%" },
  [theme.breakpoints.down("sm")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    gap: "16px",
  },
}))

/** MIT Learn's games, which live at /games. */
const GAMES: SummaryCardContent[] = [
  {
    title: "Arithmix",
    href: "/games/arithmix",
    eyebrow: "Mathematics game",
    subtitle: "Arrange the numbers. Hit the target.",
    visual: { kind: "image", src: "/images/explore/arithmix.png" },
  },
  {
    title: "HackSnack",
    href: "/games/hacksnack",
    eyebrow: "Word & logic puzzles",
    subtitle: "Three clues. One hidden code. Can you crack it?",
    visual: { kind: "image", src: "/images/explore/hacksnack.png" },
  },
]

/** "Play": the site's games. Fixed content: games aren't in the API. */
const PlaySection: React.FC = () => (
  <Section aria-labelledby="explore-play-title">
    <Container>
      <Columns>
        <SectionHeader
          id="explore-play-title"
          title="Play"
          subtitle="Games and puzzles"
        />
        <Cards>
          {GAMES.map((game) => (
            <li key={game.href}>
              <SummaryCard {...game} layout="medium" headingLevel={3} />
            </li>
          ))}
        </Cards>
      </Columns>
    </Container>
  </Section>
)

export default PlaySection
