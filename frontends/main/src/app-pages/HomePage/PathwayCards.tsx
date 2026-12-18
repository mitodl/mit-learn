import React from "react"
import { styled } from "ol-components"
import type { LearningResource } from "api"
import { useLearningResourcesBulkList } from "api/hooks/learningResources"
import { useFeaturedLists } from "api/hooks/featuredLists"
import { ResourceSummaryCard } from "@/page-components/SummaryCard/ResourceSummaryCard"
import { EARN, EXPLORE, LEARN } from "@/common/urls"
import { useExploreHref } from "@/common/useExploreHref"
import CtaLink from "./CtaLink"
import {
  ITEM_COUNT,
  PATHWAY_LISTS_PARAMS,
  PATHWAY_SLUGS,
  pathwayResourceIds,
} from "./featuredLists"

type Pathway = {
  eyebrow: string
  title: string
  description: string
  linkLabel: string
  href: string
  /** The Earn card: dark gray, white text. */
  dark?: boolean
}

const EXPLORE_CARD: Pathway = {
  eyebrow: "Explore",
  title: "Free learning materials",
  description:
    "Ideas from MIT teaching and research, in videos, articles, podcasts, and more.",
  linkLabel: "Explore learning materials",
  href: EXPLORE,
}

const LEARN_CARD: Pathway = {
  eyebrow: "Learn",
  title: "Free MIT courses",
  description:
    "Study subjects in depth with free MIT courses, from approachable introductions to rigorous academic materials.",
  linkLabel: "Browse free courses",
  href: LEARN,
}

const EARN_CARD: Pathway = {
  eyebrow: "Earn",
  title: "Certificates and credentials",
  description:
    "Build practical expertise and earn an MIT certificate or credential through paid courses and programs.",
  linkLabel: "Browse certificates and credentials",
  href: EARN,
  dark: true,
}

const Cards = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
  gap: "24px",
  marginTop: "80px",
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    marginTop: "48px",
  },
}))

/**
 * Colors by card: the Earn card is dark. Set once here, read by the parts
 * below.
 */
const Card = styled.div<{ $dark?: boolean }>(({ theme, $dark }) => {
  const { colors } = theme.custom
  return {
    "--card-bg": $dark ? colors.darkGray2 : colors.white,
    "--card-text": $dark ? colors.white : colors.darkGray2,
    "--card-muted": $dark ? colors.silverGrayLight : colors.silverGrayDark,
    "--card-rule": $dark ? colors.darkGray1 : colors.lightGray2,
    display: "flex",
    flexDirection: "column",
    gap: "24px",
    padding: "32px",
    backgroundColor: "var(--card-bg)",
    border: `1px solid ${colors.lightGray2}`,
    borderRadius: "8px",
    filter: "drop-shadow(0 12px 20px rgba(139, 149, 158, 0.25))",
    [theme.breakpoints.down("sm")]: {
      padding: "24px",
    },
  }
})

const Intro = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "10px",
})

const Eyebrow = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  textTransform: "uppercase",
  color: "var(--card-muted)",
  margin: 0,
}))

const CardTitle = styled.h2(({ theme }) => ({
  ...theme.typography.h4,
  color: "var(--card-text)",
  margin: 0,
}))

/** Three lines tall, so the cards' "Featured" lists line up. */
const Description = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: "var(--card-muted)",
  minHeight: "54px",
  margin: 0,
  [theme.breakpoints.down("md")]: {
    minHeight: 0,
  },
}))

const Featured = styled.div({
  display: "flex",
  flexDirection: "column",
  flex: "1 0 auto",
})

const FeaturedLabel = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  color: "var(--card-muted)",
  paddingBottom: "8px",
  borderBottom: "1px solid var(--card-rule)",
  margin: 0,
}))

const Items = styled.ul({
  listStyle: "none",
  margin: 0,
  padding: 0,
})

/** Items are divided by rules; the card pads itself above and below. */
const Item = styled.li({
  borderBottom: "1px solid var(--card-rule)",
})

/** At the bottom, so the three cards' links line up whatever their items. */
const LinkRow = styled.div({
  marginTop: "auto",
  paddingTop: "24px",
})

const PathwayCard: React.FC<{
  pathway: Pathway
  resources: LearningResource[]
  isLoading: boolean
}> = ({ pathway, resources, isLoading }) => {
  const itemLayout = {
    layout: "row-compact",
    frame: "none",
    surface: pathway.dark ? "dark" : "light",
    headingLevel: 3,
  } as const
  return (
    <Card
      $dark={pathway.dark}
      data-testid={`pathway-${pathway.eyebrow.toLowerCase()}`}
    >
      <Intro>
        <Eyebrow>{pathway.eyebrow}</Eyebrow>
        <CardTitle>{pathway.title}</CardTitle>
        <Description>{pathway.description}</Description>
      </Intro>
      <Featured>
        <FeaturedLabel>Featured</FeaturedLabel>
        <Items aria-busy={isLoading}>
          {isLoading
            ? Array.from({ length: ITEM_COUNT }, (_, i) => (
                <Item key={i} aria-hidden>
                  <ResourceSummaryCard {...itemLayout} isLoading />
                </Item>
              ))
            : resources.map((resource) => (
                <Item key={resource.id}>
                  <ResourceSummaryCard {...itemLayout} resource={resource} />
                </Item>
              ))}
        </Items>
        <LinkRow>
          <CtaLink href={pathway.href} light={pathway.dark}>
            {pathway.linkLabel}
          </CtaLink>
        </LinkRow>
      </Featured>
    </Card>
  )
}

/**
 * Explore, Learn and Earn: three ways in, each featuring the first two items
 * of its featured list slot. An empty slot features nothing.
 */
const PathwayCards: React.FC = () => {
  // The route prefetches both queries.
  const lists = useFeaturedLists(PATHWAY_LISTS_PARAMS)
  const resources = useLearningResourcesBulkList(
    lists.data ? pathwayResourceIds(lists.data.results) : [],
  )
  const isLoading = lists.isLoading || resources.isLoading
  const exploreHref = useExploreHref()

  const byId = new Map(
    resources.data?.map((resource) => [resource.id, resource]),
  )
  const featured = (slug: string): LearningResource[] =>
    (
      lists.data?.results
        .find((list) => list.slug === slug)
        ?.resource_ids.slice(0, ITEM_COUNT) ?? []
    )
      .map((id) => byId.get(id))
      .filter((resource) => resource !== undefined)

  return (
    <Cards>
      <PathwayCard
        pathway={{ ...EXPLORE_CARD, href: exploreHref }}
        resources={featured(PATHWAY_SLUGS.explore)}
        isLoading={isLoading}
      />
      <PathwayCard
        pathway={LEARN_CARD}
        resources={featured(PATHWAY_SLUGS.learn)}
        isLoading={isLoading}
      />
      <PathwayCard
        pathway={EARN_CARD}
        resources={featured(PATHWAY_SLUGS.earn)}
        isLoading={isLoading}
      />
    </Cards>
  )
}

export default PathwayCards
