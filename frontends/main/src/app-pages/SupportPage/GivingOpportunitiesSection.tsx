import React from "react"
import Image from "next/image"
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  styled,
} from "ol-components"
import { ButtonLink } from "@mitodl/smoot-design"
import {
  RiArrowDownSLine,
  RiArrowRightLine,
  RiMacbookLine,
  RiStackLine,
} from "@remixicon/react"
import { Section, SectionInner, SectionTitle } from "./SectionLayout"
import { ONE_PAGER_URLS, OPEN_LEARNING_GIVE_URL } from "./links"

const Inner = styled(SectionInner)(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "40px",
  [theme.breakpoints.down("sm")]: {
    gap: "24px",
  },
}))

const Header = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

const Intro = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  gap: "24px",
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    alignItems: "stretch",
    gap: "16px",
  },
}))

const Lead = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  fontSize: theme.typography.pxToRem(18),
  lineHeight: theme.typography.pxToRem(26),
  flex: 1,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  strong: {
    fontWeight: theme.typography.fontWeightBold,
  },
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body1Loose,
  },
}))

const Opportunities = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
})

const Item = styled(Accordion)(({ theme }) => ({
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "8px",
  boxShadow: "none",
  // MUI draws a divider above each accordion; the cards are spaced instead.
  "&::before": {
    display: "none",
  },
  "&:first-of-type, &:last-of-type": {
    borderRadius: "8px",
  },
}))

const Summary = styled(AccordionSummary)(({ theme }) => ({
  padding: "20px",
  gap: "20px",
  "& .MuiAccordionSummary-content": {
    alignItems: "center",
    gap: "20px",
    margin: 0,
    minWidth: 0,
  },
  "& .MuiAccordionSummary-expandIconWrapper": {
    color: theme.custom.colors.darkGray2,
    svg: {
      width: "24px",
      height: "24px",
    },
  },
  [theme.breakpoints.down("sm")]: {
    padding: "16px",
    gap: "12px",
    "& .MuiAccordionSummary-content": {
      gap: "12px",
    },
  },
}))

/** 40px icon, 4px inset, 8px tile padding: a 64px light-gray tile. */
const IconTile = styled.span(({ theme }) => ({
  display: "flex",
  flexShrink: 0,
  padding: "12px",
  borderRadius: "8px",
  backgroundColor: theme.custom.colors.lightGray1,
  color: theme.custom.colors.silverGrayDark,
  "svg, img": {
    display: "block",
    width: "40px",
    height: "40px",
  },
  [theme.breakpoints.down("sm")]: {
    padding: "8px",
    "svg, img": {
      width: "32px",
      height: "32px",
    },
  },
}))

const SummaryText = styled.span(({ theme }) => ({
  flex: 1,
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "2px",
  textAlign: "left",
  color: theme.custom.colors.darkGray2,
}))

const ItemTitle = styled.span(({ theme }) => ({
  ...theme.typography.h4,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h5,
  },
}))

const ItemSummary = styled.span(({ theme }) => ({
  ...theme.typography.body1,
  color: theme.custom.colors.silverGrayDark,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body2,
  },
}))

/** Indented to line up with the title, past the 64px tile and its 20px gap. */
const Details = styled(AccordionDetails)(({ theme }) => ({
  ...theme.typography.body1Loose,
  display: "flex",
  flexDirection: "column",
  alignItems: "flex-start",
  gap: "24px",
  padding: "4px 104px 28px",
  color: theme.custom.colors.darkGray2,
  p: {
    margin: 0,
  },
  [theme.breakpoints.down("md")]: {
    padding: "4px 20px 24px",
  },
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body2Loose,
    gap: "16px",
    padding: "0 16px 16px",
  },
}))

const Supports = styled.ul({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  margin: 0,
  paddingLeft: "16px",
})

const LearnMore = styled.a(({ theme }) => ({
  ...theme.typography.subtitle2,
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  color: theme.custom.colors.mitRed,
  svg: {
    width: "18px",
    height: "18px",
  },
  "&:hover": {
    textDecoration: "underline",
  },
}))

type Opportunity = {
  id: string
  title: string
  summary: string
  icon: React.ReactNode
  intro: string
  supports: string[]
  href: string
}

const OPPORTUNITIES: Opportunity[] = [
  {
    id: "personalized-learning",
    title: "Personalized learning",
    summary: "Help MIT tailor learning to each learner’s needs.",
    icon: (
      <Image src="/images/support/ai-icon.svg" alt="" width={40} height={40} />
    ),
    intro:
      "Personalized learning — an educational approach that tailors instruction, pacing, and content to meet the individual needs of each learner — is now becoming scalable with AI. Your support ensures the success of every person who learns with MIT, on campus and worldwide, by:",
    supports: [
      "Advancing MIT Learn’s AI system, including enhancing the platform’s personalized learning, tutoring, and recommendation capabilities.",
      "Developing MIT Learn’s capabilities to support a wide range of learning modules, interactive resources, and innovative educational tools.",
      "Collaborating with MIT Residential Education to support MIT students in exploring these personalized learning tools.",
    ],
    href: ONE_PAGER_URLS.personalizedLearning,
  },
  {
    id: "open-education",
    title: "Open education",
    summary: "Help keep MIT learning materials free and open.",
    icon: <RiStackLine />,
    intro:
      "Expand the global reach of MIT’s knowledge and break down barriers to learning by supporting efforts to share MIT’s educational materials freely and openly. Your gift helps grow and sustain access to:",
    supports: [
      "Openly licensed materials from 2,500+ courses spanning MIT’s entire curriculum.",
      "Online courses adapted from MIT’s in-person classes, including credentialed graduate-level MicroMasters courses.",
      "Self-paced, online learning modules on cross-disciplinary topics such as AI, climate and energy, health and medicine, and more.",
      "AI-enabled personalized learning capabilities on MIT Learn.",
    ],
    href: ONE_PAGER_URLS.openEducation,
  },
  {
    id: "global-challenges",
    title: "Solving global challenges",
    summary: "Help learners tackle challenges from AI to climate and energy.",
    icon: <RiMacbookLine />,
    intro:
      "Share MIT’s teaching philosophy with the world, expanding the Institute’s reach to 1 billion learners. MIT Open Learning’s Universal Learning initiative adapts MIT’s longstanding approach to problem-solving into broadly accessible online learning experiences that prepare learners of all backgrounds to solve complex global challenges. Your support contributes to:",
    supports: [
      "Making foundational knowledge on AI, climate and energy, healthcare and medicine, manufacturing, and more widely accessible to learners everywhere.",
      "Developing stackable and modular online learning experiences that enable anyone anywhere to learn and apply their learning the MIT way.",
      "Leveraging AI to personalize each and every learner’s journey, with customized learning materials, responsive assessments, and translations.",
      "Sustaining the program to continually offer learners the most up-to-date resources to address the most pressing challenges of our time.",
    ],
    href: ONE_PAGER_URLS.globalChallenges,
  },
]

/** All start collapsed; each opens independently. */
const GivingOpportunitiesSection: React.FC = () => (
  <Section shade="gray">
    <Inner>
      <Header>
        <SectionTitle>MIT Open Learning’s Giving Opportunities</SectionTitle>
        <Intro>
          <Lead>
            Your support helps empower millions of people worldwide with the
            educational resources and innovations to improve their lives,
            communities, and the world.{" "}
            <strong>Together, let’s reach 1 billion learners.</strong>
          </Lead>
          <ButtonLink
            variant="primary"
            size="large"
            href={OPEN_LEARNING_GIVE_URL}
          >
            Make a gift
          </ButtonLink>
        </Intro>
      </Header>
      <Opportunities>
        {OPPORTUNITIES.map((item) => (
          <Item key={item.id} disableGutters>
            <Summary
              id={`${item.id}-header`}
              aria-controls={`${item.id}-content`}
              expandIcon={<RiArrowDownSLine aria-hidden />}
            >
              <IconTile aria-hidden>{item.icon}</IconTile>
              <SummaryText>
                <ItemTitle>{item.title}</ItemTitle>
                <ItemSummary>{item.summary}</ItemSummary>
              </SummaryText>
            </Summary>
            <Details id={`${item.id}-content`}>
              <p>{item.intro}</p>
              <Supports>
                {item.supports.map((text) => (
                  <li key={text}>{text}</li>
                ))}
              </Supports>
              <LearnMore
                href={item.href}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={`Learn more about ${item.title}`}
              >
                Learn more
                <RiArrowRightLine aria-hidden />
              </LearnMore>
            </Details>
          </Item>
        ))}
      </Opportunities>
    </Inner>
  </Section>
)

export default GivingOpportunitiesSection
