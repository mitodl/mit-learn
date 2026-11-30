import Link from "next/link"
import { Typography, styled, theme, type TypographyProps } from "ol-components"
import { richTextDescription } from "./shared.styled"
import VideoResourcePlayer from "@/page-components/VideoPlayer/VideoResourcePlayer"

// Primitives shared with the other video pages, re-exported so consumers of this
// module have a single import for the page's styles.
export {
  SkipLinksNav,
  StyledBreadcrumbs,
  DurationBadge,
  PlayOverlay,
  PlayIcon,
  ThumbnailWrapper,
  VideoTitle,
} from "./shared.styled"
export { ScreenReaderOnly } from "@/page-components/VideoPlayer/shared.styled"

// ── Page shell ──

export const PageWrapper = styled.div({
  backgroundColor: "#fff",
  minHeight: "100vh",
})

export const BreadcrumbBar = styled.div(({ theme }) => ({
  padding: "18px 0 2px 0",
  borderBottom: `1px solid ${theme.custom.colors.red}`,
  [theme.breakpoints.down("sm")]: {
    padding: "12px 0 0 0",
  },
}))

export const ContentArea = styled.div(({ theme }) => ({
  padding: "56px 0 80px",
  [theme.breakpoints.down("sm")]: {
    padding: "32px 0 80px",
  },
}))

export const CategoryLabel = styled(Link, {
  shouldForwardProp: (prop) => prop !== "$short",
})<{ $short?: boolean }>(({ theme, $short }) => ({
  display: "block",
  ...theme.typography.body3,
  fontWeight: theme.typography.fontWeightBold,
  color: $short ? theme.custom.colors.darkRed : theme.custom.colors.red,
  textTransform: "uppercase",
  letterSpacing: "1.92px",
  marginBottom: "8px",
  fontSize: "12px",
  fontStyle: "normal",
  lineHeight: "150%" /* 18px */,
  "&:hover": {
    textDecoration: "underline",
  },
}))

// ── Title / meta row ──

export const VideoShareSection = styled("div")({
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  flexWrap: "wrap",
  gap: "8px",
  marginBottom: "24px",
  [theme.breakpoints.down("sm")]: {
    marginBottom: "16px",
  },
})

export const MetaRow = styled.div({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray1,
})

export const TopicText = styled.span(({ theme }) => ({
  color: theme.custom.colors.silverGrayDark,
  ...theme.typography.body2,
  lineHeight: "22px",
  paddingLeft: "8px",
}))

export const DurationText = styled.span(({ theme }) => ({
  color: theme.custom.colors.black,
  ...theme.typography.body2,
  lineHeight: "22px",
  fontWeight: theme.typography.fontWeightBold,
}))

// ── Player / description ──

export const StyledVideoResourcePlayer = styled(VideoResourcePlayer)(
  ({ theme }) => ({
    marginBottom: "40px",
    [theme.breakpoints.down("sm")]: {
      marginTop: "0",
      marginBottom: "24px",
    },
  }),
)

export const DescriptionText = styled(Typography, {
  shouldForwardProp: (prop) => prop !== "$short",
})<Pick<TypographyProps, "component"> & { $short?: boolean }>(
  ({ theme, $short }) => ({
    ...theme.typography.body1,
    ...richTextDescription,
    color: theme.custom.colors.darkGray2,
    marginBottom: "22px",
    fontSize: "18px",
    lineHeight: "30px",
    [theme.breakpoints.down("sm")]: {
      fontSize: "16px",
      lineHeight: "28px",
      marginBottom: "24px",
    },
    // Beside a short's player: 16px medium, spaced by its column.
    ...($short && {
      ...theme.typography.subtitle1,
      lineHeight: "24px",
      margin: 0,
      [theme.breakpoints.down("sm")]: {
        lineHeight: "24px",
        margin: 0,
      },
    }),
  }),
)

// ── Video short: the player, "About this video" and "Up next" side by side ──

/** A short's metadata: the duration, then its topics 8px apart. */
export const ShortMetaRow = styled.div(({ theme }) => ({
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  columnGap: "24px",
  ...theme.typography.body2,
  lineHeight: "22px",
}))

export const ShortTopics = styled.span(({ theme }) => ({
  display: "flex",
  flexWrap: "wrap",
  gap: "0 8px",
  color: theme.custom.colors.silverGrayDark,
}))

/**
 * The player (360px wide, so 640px tall) 32px from "About this video", and
 * "Up next" (290px) 32px beyond that. Below the desktop width "Up next" moves
 * under "About this video"; below tablet width all three stack.
 */
export const ShortBody = styled("div", {
  shouldForwardProp: (prop) => prop !== "$upNext",
})<{ $upNext?: boolean }>(({ theme, $upNext }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  [theme.breakpoints.up("md")]: {
    display: "grid",
    gridTemplateColumns: "360px minmax(0, 1fr)",
    gridAutoRows: "auto",
    alignItems: "start",
    gap: "0 32px",
    "& > :first-child": {
      gridRow: "span 2",
    },
  },
  ...($upNext && {
    [theme.breakpoints.up("lg")]: {
      gridTemplateColumns: "360px minmax(0, 1fr) 290px",
      "& > :first-child": {
        gridRow: "auto",
      },
    },
  }),
}))

/**
 * 360px wide (640px tall at 9:16) beside the description. Below that the
 * player keeps its own height-capped width, centred above the description.
 */
export const ShortPlayer = styled(VideoResourcePlayer)(({ theme }) => ({
  flexShrink: 0,
  borderRadius: "8px",
  [theme.breakpoints.up("md")]: {
    width: "360px",
    marginInline: 0,
  },
}))

export const ShortAbout = styled.div(({ theme }) => ({
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  padding: "32px 0",
  [theme.breakpoints.down("md")]: {
    padding: 0,
  },
}))

/** The small uppercase gray heading of a short's columns. */
const columnHeading = {
  ...theme.typography.body3,
  margin: 0,
  fontWeight: theme.typography.fontWeightBold,
  color: theme.custom.colors.silverGrayDark,
  textTransform: "uppercase",
  letterSpacing: "1.92px",
  lineHeight: "150%",
} as const

/** "About this video", followed by a rule to the column's edge. */
export const AboutHeading = styled.h2(({ theme }) => ({
  ...columnHeading,
  display: "flex",
  alignItems: "center",
  gap: "16px",
  "&::after": {
    content: '""',
    flex: 1,
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  },
}))

export const UpNext = styled.section(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  paddingTop: "32px",
  [theme.breakpoints.down("md")]: {
    paddingTop: 0,
  },
}))

export const UpNextHeading = styled.h2({
  ...columnHeading,
  paddingLeft: "16px",
})

/** The playing video's box, then the rest divided by rules. */
export const UpNextList = styled.ul(({ theme }) => ({
  listStyle: "none",
  margin: 0,
  padding: 0,
  "li:not(:first-of-type) + li": {
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  },
  a: {
    paddingTop: "8px",
    paddingBottom: "8px",
  },
}))

// ── "More from playlist" list ──

export const MoreFromTitle = styled(Typography)<
  Pick<TypographyProps, "component">
>(({ theme }) => ({
  ...theme.typography.body3,
  fontWeight: theme.typography.fontWeightBold,
  textTransform: "uppercase",
  color: theme.custom.colors.black,
  padding: "32px 0",
  lineHeight: "150%",
  letterSpacing: "1.92px",
  [theme.breakpoints.down("sm")]: {
    padding: "24px 0",
  },
}))

/**
 * A shorts playlist's "More from" heading and "View all" link on one row,
 * over a rule: 56px below the short's columns, 32px above the cards.
 */
export const ShortsMoreFromHeader = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "flex-start",
  justifyContent: "space-between",
  flexWrap: "wrap",
  gap: "8px 24px",
  margin: "24px 0 32px",
  padding: "32px 0 16px",
  borderBottom: `1px solid ${theme.custom.colors.silverGrayLight}`,
  "& > h2": {
    padding: 0,
  },
  [theme.breakpoints.down("sm")]: {
    marginBottom: "24px",
  },
}))

export const ShortsSeeAllLink = styled(Link)(({ theme }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  ...theme.typography.subtitle1,
  lineHeight: "150%",
  color: theme.custom.colors.red,
  textDecoration: "none",
  "&:hover": { textDecoration: "underline" },
  svg: {
    width: "16px",
    height: "16px",
  },
}))

export const MoreFromList = styled.div({
  display: "flex",
  flexDirection: "column",
})

export const MoreFromItem = styled(Link)({
  display: "flex",
  alignItems: "flex-start",
  gap: "24px",
  padding: "24px 0",
  borderBottom: `1px solid ${theme.custom.colors.lightGray2}`,
  textDecoration: "none",
  "&:hover .mf-title": { color: theme.custom.colors.red },

  "&:hover .video-card-title, &:focus-visible .video-card-title": {
    color: theme.custom.colors.red,
  },

  "&:hover .play-overlay": {
    opacity: 0.5,
  },

  "&:focus-visible .play-overlay": {
    opacity: 0.5,
  },

  "&:first-child": {
    padding: "0 0 24px 0",
  },

  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
  },
})

export const MoreFromTextSide = styled.div(({ theme }) => ({
  flex: 1,
  minWidth: 0,
  paddingTop: "17px",
  [theme.breakpoints.down("sm")]: {
    paddingTop: 0,
  },
}))

export const MoreFromItemTitle = styled(Typography)({
  ...theme.typography.subtitle2,
  fontWeight: theme.typography.fontWeightBold,
  color: theme.custom.colors.black,
  transition: "color 0.15s",
  marginBottom: "4px",
  fontSize: "20px",
  lineHeight: "26px" /* 130% */,
})

/*
 * The Pick<TypographyProps, "component"> generic is what allows
 * component="div" at the call site. A sanitized OVS description contains block elements (<p>, <ul>), which are invalid inside Typography's default element for these variants (<p>).
 */
export const MoreFromItemMeta = styled(Typography)<
  Pick<TypographyProps, "component">
>({
  /* Clamped to a couple of lines, so a real list would blow the box out.
     Anchors are already stripped by the component; flatten the rest. */
  "p, ul, ol, li": {
    display: "inline",
    margin: 0,
    padding: 0,
    listStyle: "none",
  },
  "p + p::before, li + li::before": { content: '" "' },
  ...theme.typography.body2,
  color: theme.custom.colors.silverGrayDark,
  overflow: "hidden",
  display: "-webkit-box",
  WebkitLineClamp: 2,
  WebkitBoxOrient: "vertical",
  lineHeight: "22px",
})

export const SeeAllLink = styled(Link)(({ theme }) => ({
  display: "inline-flex",
  alignItems: "center",
  marginTop: "40px",
  ...theme.typography.body1,
  color: theme.custom.colors.red,
  fontWeight: theme.typography.fontWeightMedium,
  lineHeight: "150%",
  textDecoration: "none",
  "&:hover": { textDecoration: "underline" },
  [theme.breakpoints.down("sm")]: {
    marginTop: "28px",
  },
}))

/** Mobile-only gap between "More from" rows; collapses to nothing on desktop. */
export const SpacerBlock = styled.div(({ theme }) => ({
  "& .spacer-block": {
    display: "none",
  },
  [theme.breakpoints.down("sm")]: {
    height: "8px",
    "& .spacer-block": {
      display: "block",
    },
  },
}))

/** Row placeholder matching a "More from" item while the playlist loads. */
export const MoreFromSkeletonRow = styled.div(({ theme }) => ({
  display: "flex",
  gap: 16,
  padding: "16px 0",
  borderBottom: `1px solid ${theme.custom.colors.lightGray2}`,
}))
