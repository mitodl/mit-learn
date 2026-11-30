import React from "react"
import Link from "next/link"
import { styled, type Theme } from "ol-components"
import { ButtonLink, VisuallyHidden } from "@mitodl/smoot-design"
import { RiPlayFill } from "@remixicon/react"
import { formatDurationClockTime } from "ol-utilities"
import type { VideoResource } from "api/v1"
import { addExternalLinkTargets } from "@/common/utils"
import VideoContainer from "./VideoContainer"
import { ShortImage } from "./ShortsGrid"
import { richTextDescription } from "./shared.styled"

/** The newest short, then how many more are listed beside it. */
export const FEATURED_SHORTS_COUNT = 4

const duration = (video: VideoResource) =>
  video.video?.duration ? formatDurationClockTime(video.video.duration) : null

/**
 * A gray panel: the pick's 9:16 thumbnail, its text, then the list. Below
 * the desktop width the list moves under the other two; on phones all three
 * stack.
 */
const Panel = styled.section(({ theme }) => ({
  display: "flex",
  overflow: "hidden",
  borderRadius: "8px",
  backgroundColor: theme.custom.colors.lightGray1,
  marginBottom: "48px",
  [theme.breakpoints.down("lg")]: {
    flexWrap: "wrap",
  },
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    marginBottom: "32px",
  },
}))

const PickThumbnail = styled(Link)(({ theme }) => ({
  position: "relative",
  flexShrink: 0,
  width: "320px",
  aspectRatio: "9/16",
  overflow: "hidden",
  borderRadius: "8px",
  backgroundColor: theme.custom.colors.black,
  [theme.breakpoints.down("md")]: {
    width: "240px",
  },
  [theme.breakpoints.down("sm")]: {
    width: "100%",
    aspectRatio: "4/5",
  },
}))

const PickText = styled.div(({ theme }) => ({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  padding: "32px",
  [theme.breakpoints.down("sm")]: {
    padding: "24px 16px",
    gap: "16px",
  },
}))

const Heading = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

/** The small uppercase labels: above the pick's title, and the list's. */
const labelStyle = (theme: Theme) => ({
  ...theme.typography.body3,
  fontWeight: theme.typography.fontWeightBold,
  lineHeight: "150%",
  letterSpacing: "1.92px",
  textTransform: "uppercase" as const,
  margin: 0,
})

const Eyebrow = styled.p(({ theme }) => ({
  ...labelStyle(theme),
  color: theme.custom.colors.darkRed,
}))

const PickTitle = styled.h2(({ theme }) => ({
  ...theme.typography.h3,
  color: theme.custom.colors.black,
  margin: 0,
  a: {
    color: "inherit",
    textDecoration: "none",
    transition: "color 0.2s",
  },
  "a:hover, a:focus-visible": {
    color: theme.custom.colors.red,
  },
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h4,
  },
}))

const PickDetails = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

/** Rich text (sanitized during ETL), clamped so a long one can't push the
 * button below the thumbnail. */
const PickDescription = styled.div(({ theme }) => ({
  ...richTextDescription,
  ...theme.typography.body1,
  lineHeight: "26px",
  color: theme.custom.colors.darkGray2,
  overflow: "hidden",
  display: "-webkit-box",
  WebkitLineClamp: 6,
  WebkitBoxOrient: "vertical",
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body2,
    lineHeight: "22px",
  },
}))

const PickMeta = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  lineHeight: "22px",
  color: theme.custom.colors.black,
  margin: 0,
}))

const PlayButton = styled(ButtonLink)({
  alignSelf: "flex-start",
  minWidth: "120px",
  marginTop: "24px",
})

const More = styled.div(({ theme }) => ({
  flexShrink: 0,
  width: "290px",
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  padding: "32px 16px 0",
  borderLeft: `1px solid ${theme.custom.colors.lightGray2}`,
  // Under the pick, full width, the list's items side by side.
  [theme.breakpoints.down("lg")]: {
    width: "100%",
    padding: "24px 16px",
    borderLeft: "none",
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  },
}))

const MoreHeading = styled.h2(({ theme }) => ({
  ...labelStyle(theme),
  color: theme.custom.colors.silverGrayDark,
  paddingLeft: "16px",
}))

const MoreList = styled.ul(({ theme }) => ({
  listStyle: "none",
  margin: 0,
  padding: 0,
  "li + li": {
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  },
  [theme.breakpoints.down("lg")]: {
    display: "grid",
    gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
    "li + li": {
      borderTop: "none",
      borderLeft: `1px solid ${theme.custom.colors.lightGray2}`,
    },
  },
  [theme.breakpoints.down("sm")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    "li + li": {
      borderLeft: "none",
      borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
    },
  },
}))

const MoreLink = styled(Link)(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  gap: "16px",
  padding: "16px 12px",
  textDecoration: "none",
  "&:hover .more-title, &:focus-visible .more-title": {
    color: theme.custom.colors.red,
  },
}))

const MoreThumbnail = styled.span(({ theme }) => ({
  position: "relative",
  flexShrink: 0,
  width: "72px",
  height: "128px",
  overflow: "hidden",
  borderRadius: "8px",
  backgroundColor: theme.custom.colors.black,
}))

const MoreText = styled.span({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const MoreTitle = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.darkGray2,
  transition: "color 0.2s",
}))

const MoreDuration = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.silverGrayDark,
}))

type FeaturedShortsProps = {
  /** The newest shorts first: the pick, then the ones listed beside it. */
  videos: VideoResource[]
  getHref: (video: VideoResource) => string
}

/**
 * The top of a shorts playlist page: its newest short as the editor's pick,
 * with the next few listed beside it. The page's grid follows with the rest.
 */
const FeaturedShorts: React.FC<FeaturedShortsProps> = ({ videos, getHref }) => {
  const [pick, ...others] = videos.slice(0, FEATURED_SHORTS_COUNT)
  if (!pick) return null
  const href = getHref(pick)
  const pickDuration = duration(pick)
  const meta = [
    pickDuration,
    ...(pick.topics ?? []).map((topic) => topic.name).slice(0, 2),
  ]
    .filter(Boolean)
    .join(" · ")
  return (
    <VideoContainer>
      <Panel aria-labelledby="featured-short-title">
        {/* The title and the Play button already link here. */}
        <PickThumbnail href={href} aria-hidden tabIndex={-1}>
          <ShortImage
            video={pick}
            sizes="(max-width: 600px) 100vw, 320px"
            eager
            highPriority
          />
        </PickThumbnail>
        <PickText>
          <Heading>
            <Eyebrow>Editor’s pick</Eyebrow>
            <PickTitle id="featured-short-title">
              <Link href={href}>{pick.title}</Link>
            </PickTitle>
          </Heading>
          <PickDetails>
            {pick.description && (
              <PickDescription
                dangerouslySetInnerHTML={{
                  __html: addExternalLinkTargets(pick.description),
                }}
              />
            )}
            {meta && <PickMeta>{meta}</PickMeta>}
            <PlayButton
              href={href}
              variant="primary"
              size="medium"
              startIcon={<RiPlayFill />}
            >
              Play<VisuallyHidden> {pick.title}</VisuallyHidden>
            </PlayButton>
          </PickDetails>
        </PickText>
        {others.length > 0 && (
          <More>
            <MoreHeading>Also new this month</MoreHeading>
            <MoreList>
              {others.map((video) => {
                const time = duration(video)
                return (
                  <li key={video.id}>
                    <MoreLink href={getHref(video)}>
                      <MoreThumbnail aria-hidden>
                        <ShortImage video={video} sizes="72px" eager />
                      </MoreThumbnail>
                      <MoreText>
                        <MoreTitle className="more-title">
                          {video.title}
                        </MoreTitle>
                        {time && <MoreDuration>{time}</MoreDuration>}
                      </MoreText>
                    </MoreLink>
                  </li>
                )
              })}
            </MoreList>
          </More>
        )}
      </Panel>
    </VideoContainer>
  )
}

export default FeaturedShorts
