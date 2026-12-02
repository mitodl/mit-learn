import React from "react"
import Link from "next/link"
import { styled, type Theme } from "ol-components"
import { ButtonLink, VisuallyHidden } from "@mitodl/smoot-design"
import { RiPlayFill } from "@remixicon/react"
import { formatDurationClockTime } from "ol-utilities"
import type { VideoResource } from "api/v1"
import { addExternalLinkTargets } from "@/common/utils"
import VideoContainer from "./VideoContainer"
import { ListingShortCards, ShortDurationBadge, ShortImage } from "./ShortsGrid"
import ShortRow from "./ShortRow"
import { richTextDescription } from "./shared.styled"

/** The newest short and the four listed beside it. */
export const FEATURED_SHORTS_COUNT = 5

const duration = (video: VideoResource) =>
  video.video?.duration ? formatDurationClockTime(video.video.duration) : null

/**
 * A gray panel: the pick's 9:16 thumbnail, its text, then the list. Below
 * the desktop width the list moves under the other two; on phones all three
 * stack, the text first.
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
    paddingBottom: "24px",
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
    width: "calc(100% - 32px)",
    margin: "0 16px",
  },
}))

/** On phones, the pick's thumbnail shows its duration and a play button. */
const PhoneOnly = styled.span(({ theme }) => ({
  [theme.breakpoints.up("sm")]: {
    display: "none",
  },
}))

const PickPlayIcon = styled.span({
  position: "absolute",
  top: "50%",
  left: "50%",
  transform: "translate(-50%, -50%)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "92px",
  height: "92px",
  borderRadius: "50%",
  backgroundColor: "rgba(255, 255, 255, 0.25)",
  color: "#fff",
  svg: { width: "44px", height: "44px" },
})

const PickText = styled.div(({ theme }) => ({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  padding: "32px",
  [theme.breakpoints.down("sm")]: {
    order: -1,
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

/** Kept for screen readers where the design has no visible label. */
const visuallyHidden = {
  position: "absolute" as const,
  width: "1px",
  height: "1px",
  margin: "-1px",
  padding: 0,
  border: 0,
  overflow: "hidden",
  clip: "rect(0 0 0 0)",
  whiteSpace: "nowrap" as const,
}

/** Shown below desktop width; the desktop panel has no visible label. */
const Eyebrow = styled.p(({ theme }) => ({
  ...labelStyle(theme),
  color: theme.custom.colors.darkRed,
  [theme.breakpoints.up("lg")]: visuallyHidden,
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
  [theme.breakpoints.up("lg")]: {
    ...theme.typography.h2,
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
  [theme.breakpoints.down("sm")]: {
    color: theme.custom.colors.darkGray2,
  },
}))

const PlayButton = styled(ButtonLink)(({ theme }) => ({
  alignSelf: "flex-start",
  minWidth: "120px",
  marginTop: "24px",
  [theme.breakpoints.down("sm")]: {
    alignSelf: "stretch",
    marginTop: "8px",
  },
}))

const More = styled.div(({ theme }) => ({
  flexShrink: 0,
  width: "290px",
  display: "flex",
  flexDirection: "column",
  justifyContent: "center",
  gap: "24px",
  padding: "16px 12px",
  borderLeft: `1px solid ${theme.custom.colors.lightGray2}`,
  // Under the pick, full width, the list's items side by side.
  [theme.breakpoints.down("lg")]: {
    width: "100%",
    padding: "24px 16px",
    borderLeft: "none",
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  },
  [theme.breakpoints.down("sm")]: {
    padding: "24px 16px 0",
    borderTop: "none",
  },
}))

const MoreHeading = styled.h2(({ theme }) => ({
  ...labelStyle(theme),
  color: theme.custom.colors.silverGrayDark,
  paddingLeft: "16px",
  // The desktop column has no visible heading.
  [theme.breakpoints.up("lg")]: visuallyHidden,
  [theme.breakpoints.down("sm")]: {
    paddingLeft: 0,
  },
}))

const MoreList = styled.ul(({ theme }) => ({
  listStyle: "none",
  margin: 0,
  padding: 0,
  "li + li": {
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  },
  // In the desktop column: rows 8px apart from their rules, the first
  // flush with the column's top padding.
  [theme.breakpoints.up("lg")]: {
    "li a": { padding: "8px 12px" },
    "li:first-of-type a": { paddingTop: 0 },
  },
  [theme.breakpoints.down("lg")]: {
    display: "grid",
    gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
    "li + li": {
      borderTop: "none",
      borderLeft: `1px solid ${theme.custom.colors.lightGray2}`,
    },
  },
  // Two by two on small tablets.
  [theme.breakpoints.between("sm", "md")]: {
    gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
    "li:nth-of-type(odd)": { borderLeft: "none" },
    "li:nth-of-type(n + 3)": {
      borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
    },
  },
  // Phones show the list as cards instead.
  [theme.breakpoints.down("sm")]: {
    display: "none",
  },
}))

const MoreCards = styled(ListingShortCards)(({ theme }) => ({
  [theme.breakpoints.up("sm")]: {
    display: "none",
  },
  [theme.breakpoints.down("sm")]: {
    columnGap: "16px",
  },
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
          <PhoneOnly>
            {pickDuration && (
              <ShortDurationBadge>{pickDuration}</ShortDurationBadge>
            )}
            <PickPlayIcon>
              <RiPlayFill />
            </PickPlayIcon>
          </PhoneOnly>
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
              {others.map((video) => (
                <li key={video.id}>
                  <ShortRow video={video} href={getHref(video)} />
                </li>
              ))}
            </MoreList>
            <MoreCards videos={others} getHref={getHref} />
          </More>
        )}
      </Panel>
    </VideoContainer>
  )
}

export default FeaturedShorts
