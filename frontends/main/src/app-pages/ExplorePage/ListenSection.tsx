"use client"

import React from "react"
import Image from "next/image"
import DOMPurify from "isomorphic-dompurify"
import { Container, LinkAdapter, Skeleton, styled } from "ol-components"
import { ButtonLink } from "@mitodl/smoot-design"
import { RiPlayFill } from "@remixicon/react"
import type { LearningResource } from "api"
import { DEFAULT_RESOURCE_IMG, formatDuration } from "ol-utilities"
import { SEARCH_PODCASTS } from "@/common/urls"
import { resourceDrawerPushUrl } from "@/page-components/LearningResourceDrawer/resourceDrawerPushUrl"
import SectionHeader from "./SectionHeader"
import EpisodeList from "./EpisodeList"
import useExploreResources from "./useExploreResources"
import { EPISODE_SLICES } from "./queryParams"

const Section = styled.section(({ theme }) => ({
  padding: "80px 0 96px",
  [theme.breakpoints.down("md")]: {
    padding: "48px 0",
  },
}))

const Columns = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "minmax(0, 662fr) minmax(0, 566fr)",
  gap: "48px",
  alignItems: "start",
  marginTop: "40px",
  [theme.breakpoints.down("lg")]: {
    gap: "24px",
  },
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    marginTop: "24px",
  },
}))

const Panel = styled.article(({ theme }) => ({
  position: "relative",
  display: "flex",
  flexDirection: "column",
  gap: "32px",
  padding: "40px 48px",
  borderRadius: "8px",
  backgroundColor: theme.custom.colors.darkGray2,
  color: theme.custom.colors.white,
  [theme.breakpoints.down("sm")]: {
    padding: "24px 16px",
  },
}))

const Badges = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  gap: "16px",
  color: theme.custom.colors.silverGray,
}))

const FeaturedBadge = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  padding: "4px 12px",
  border: `0.5px solid ${theme.custom.colors.silverGrayDark}`,
  borderRadius: "4px",
  textTransform: "uppercase",
  "&::before": {
    content: '""',
    width: "6px",
    height: "6px",
    borderRadius: "50%",
    backgroundColor: theme.custom.colors.brightRed,
  },
}))

const EditorsPick = styled.span(({ theme }) => ({
  ...theme.typography.body2,
}))

const Details = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "64px",
})

const Content = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "flex-start",
  gap: "32px",
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    gap: "16px",
  },
}))

const Cover = styled.div(({ theme }) => ({
  position: "relative",
  flexShrink: 0,
  width: "160px",
  height: "160px",
  borderRadius: "4px",
  overflow: "hidden",
  backgroundColor: theme.custom.colors.darkGray1,
}))

const Text = styled.div({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "16px",
})

const Offeror = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  margin: 0,
}))

const Title = styled.h3(({ theme }) => ({
  ...theme.typography.h4,
  margin: 0,
}))

const TitleLink = styled(LinkAdapter)(({ theme }) => ({
  color: theme.custom.colors.white,
  textDecoration: "none",
  "&:hover": { textDecoration: "underline" },
}))

const Description = styled.p(({ theme }) => ({
  ...theme.typography.body2Loose,
  margin: 0,
  display: "-webkit-box",
  WebkitBoxOrient: "vertical",
  WebkitLineClamp: 4,
  overflow: "hidden",
}))

const Play = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

/** Bar heights from the design; the first 18 bars are "played". */
const WAVE = [
  40, 40, 26, 26, 14, 14, 34, 34, 14, 14, 32, 40, 34, 20, 20, 20, 20, 40, 26,
  40, 26, 26, 26, 26, 26, 18, 30, 30, 40, 40, 32, 32, 20, 20, 40, 40, 26, 26,
  40, 40, 24, 26, 40, 20, 16, 14, 8,
]
const PLAYED = 18

const Wave = styled.div({
  display: "flex",
  alignItems: "center",
  gap: "8px",
  height: "40px",
  overflow: "hidden",
})

const Bar = styled("span", {
  shouldForwardProp: (prop) => prop !== "played",
})<{ played: boolean }>(({ theme, played }) => ({
  flexShrink: 0,
  width: "4px",
  borderRadius: "2px",
  backgroundColor: played
    ? theme.custom.colors.brightRed
    : theme.custom.colors.darkGray1,
}))

const Cta = styled.div({
  display: "flex",
  alignItems: "center",
  flexWrap: "wrap",
  gap: "24px",
})

const Meta = styled.span(({ theme }) => ({
  ...theme.typography.body3,
}))

const More = styled.div({
  display: "flex",
  flexDirection: "column",
  minWidth: 0,
})

const MoreTitle = styled.h3(({ theme }) => ({
  ...theme.typography.subtitle1,
  lineHeight: 1.5,
  color: theme.custom.colors.black,
  margin: 0,
  paddingBottom: "24px",
  borderBottom: `2px solid ${theme.custom.colors.silverGray}`,
}))

/** Plain text: descriptions can carry markup from their source. */
const plainText = (html: string | null | undefined) =>
  DOMPurify.sanitize(html ?? "", { ALLOWED_TAGS: [] })

const FeaturedEpisode: React.FC<{ resource: LearningResource }> = ({
  resource,
}) => {
  const duration =
    resource.resource_type === "podcast_episode"
      ? formatDuration(resource.podcast_episode.duration ?? "")
      : ""
  const description = plainText(resource.description)
  return (
    <Panel aria-labelledby="explore-listen-feature-title">
      <Badges>
        <FeaturedBadge>Featured</FeaturedBadge>
        <EditorsPick>Editor&rsquo;s pick</EditorsPick>
      </Badges>
      <Details>
        <Content>
          <Cover>
            <Image
              src={resource.image?.url || DEFAULT_RESOURCE_IMG}
              alt=""
              fill
              sizes="160px"
              style={{ objectFit: "cover" }}
            />
          </Cover>
          <Text>
            {resource.offered_by?.name && (
              <Offeror>{resource.offered_by.name}</Offeror>
            )}
            <Title id="explore-listen-feature-title">
              <TitleLink
                href={resource.learn_url}
                pushUrl={() => resourceDrawerPushUrl(resource)}
              >
                {resource.title}
              </TitleLink>
            </Title>
            {description && (
              <Description
                // Sanitized above to plain text; set as HTML so its
                // entities (&amp;) read as characters.
                dangerouslySetInnerHTML={{ __html: description }}
              />
            )}
          </Text>
        </Content>
        <Play>
          <Wave aria-hidden>
            {WAVE.map((height, i) => (
              <Bar key={i} played={i < PLAYED} style={{ height }} />
            ))}
          </Wave>
          <Cta>
            <ButtonLink
              href={resource.learn_url}
              size="large"
              startIcon={<RiPlayFill aria-hidden />}
              aria-describedby="explore-listen-feature-title"
            >
              Play episode
            </ButtonLink>
            {duration && <Meta>{duration}</Meta>}
          </Cta>
        </Play>
      </Details>
    </Panel>
  )
}

const MORE_COUNT = EPISODE_SLICES.more[1] - EPISODE_SLICES.more[0]

/** "Listen": a featured podcast episode, and five more beside it. */
const ListenSection: React.FC = () => {
  const { listen, episodesLoading } = useExploreResources()
  if (!episodesLoading && !listen.feature) return null
  return (
    <Section aria-labelledby="explore-listen-title">
      <Container>
        <SectionHeader
          id="explore-listen-title"
          title="Listen"
          subtitle="Podcasts and conversations from MIT."
          cta={{ label: "Browse podcasts", href: SEARCH_PODCASTS }}
        />
        <Columns>
          {episodesLoading || !listen.feature ? (
            <Skeleton variant="rectangular" height={540} />
          ) : (
            <FeaturedEpisode resource={listen.feature} />
          )}
          {(episodesLoading || listen.more.length > 0) && (
            <More>
              <MoreTitle>More episodes</MoreTitle>
              <EpisodeList
                episodes={listen.more}
                isLoading={episodesLoading}
                count={MORE_COUNT}
                variant="rules"
              />
            </More>
          )}
        </Columns>
      </Container>
    </Section>
  )
}

export default ListenSection
