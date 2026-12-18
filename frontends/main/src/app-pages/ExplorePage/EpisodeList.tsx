import React, { useId } from "react"
import { LinkAdapter, Skeleton, styled } from "ol-components"
import { RiPlayFill } from "@remixicon/react"
import type { LearningResource } from "api"
import { formatDuration } from "ol-utilities"
import { resourceDrawerPushUrl } from "@/page-components/LearningResourceDrawer/resourceDrawerPushUrl"

/**
 * "box": a bordered list, rows divided by rules (the featured row).
 * "rules": rows divided by rules, with no border around them (Listen).
 */
type Variant = "box" | "rules"

const List = styled("ul", {
  shouldForwardProp: (prop) => prop !== "variant",
})<{ variant: Variant }>(({ theme, variant }) => ({
  listStyle: "none",
  margin: 0,
  padding: 0,
  ...(variant === "box" && {
    border: `1px solid ${theme.custom.colors.lightGray2}`,
    borderRadius: "8px",
    backgroundColor: theme.custom.colors.white,
    overflow: "hidden",
  }),
  "> li": {
    borderBottom: `1px solid ${theme.custom.colors.lightGray2}`,
  },
  ...(variant === "box" && { "> li:last-of-type": { borderBottom: "none" } }),
}))

const Row = styled("div", {
  shouldForwardProp: (prop) => prop !== "variant",
})<{ variant: Variant }>(({ theme, variant }) => ({
  position: "relative",
  display: "flex",
  alignItems: "center",
  gap: "24px",
  padding: variant === "box" ? "16px" : "24px 16px",
  "&:hover .episode-title": {
    color: theme.custom.colors.red,
    textDecoration: "underline",
  },
}))

const Text = styled.div({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const Eyebrow = styled.span(({ theme }) => ({
  ...theme.typography.body3,
  color: theme.custom.colors.silverGrayDark,
}))

/** Its `::after` covers the row, so the whole row opens the episode. */
const TitleLink = styled(LinkAdapter)(({ theme }) => ({
  ...theme.typography.subtitle2,
  color: theme.custom.colors.darkGray2,
  textDecoration: "none",
  display: "-webkit-box",
  WebkitBoxOrient: "vertical",
  WebkitLineClamp: 2,
  overflow: "hidden",
  "&::after": { content: '""', position: "absolute", inset: 0 },
}))

const Meta = styled.span(({ theme }) => ({
  ...theme.typography.body4,
  flexShrink: 0,
  color: theme.custom.colors.darkGray1,
}))

/** Decoration: the row itself is the link. */
const PlaySquare = styled.span(({ theme }) => ({
  flexShrink: 0,
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "48px",
  height: "48px",
  border: `1.5px solid ${theme.custom.colors.darkGray2}`,
  borderRadius: "4px",
  backgroundColor: theme.custom.colors.white,
  color: theme.custom.colors.darkGray2,
  svg: { width: "20px", height: "20px" },
}))

const episodeDuration = (resource: LearningResource) =>
  resource.resource_type === "podcast_episode"
    ? formatDuration(resource.podcast_episode.duration ?? "")
    : ""

const Episode: React.FC<{ resource: LearningResource; variant: Variant }> = ({
  resource,
  variant,
}) => {
  const metaId = useId()
  const duration = episodeDuration(resource)
  return (
    <li>
      <Row variant={variant}>
        <Text>
          <Eyebrow>Podcast</Eyebrow>
          <TitleLink
            className="episode-title"
            href={resource.learn_url}
            pushUrl={() => resourceDrawerPushUrl(resource)}
            aria-describedby={duration ? metaId : undefined}
          >
            {resource.title}
          </TitleLink>
        </Text>
        {duration && <Meta id={metaId}>{duration}</Meta>}
        <PlaySquare aria-hidden>
          <RiPlayFill />
        </PlaySquare>
      </Row>
    </li>
  )
}

type EpisodeListProps = {
  episodes: LearningResource[]
  isLoading?: boolean
  /** How many placeholder rows to show while loading. */
  count: number
  variant: Variant
  className?: string
}

/** Podcast episodes as a list of rows; each opens the episode's drawer. */
const EpisodeList: React.FC<EpisodeListProps> = ({
  episodes,
  isLoading,
  count,
  variant,
  className,
}) => (
  <List variant={variant} className={className}>
    {isLoading
      ? Array.from({ length: count }, (_, i) => (
          <li key={i}>
            <Row variant={variant} aria-busy="true">
              <Text>
                <Skeleton variant="text" width="20%" />
                <Skeleton variant="text" width="70%" />
              </Text>
            </Row>
          </li>
        ))
      : episodes.map((resource) => (
          <Episode key={resource.id} resource={resource} variant={variant} />
        ))}
  </List>
)

export default EpisodeList
