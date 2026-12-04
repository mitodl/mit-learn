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

export const ContentArea = styled.div<{ $short?: boolean }>(
  ({ theme, $short }) => ({
    padding: "56px 0 80px",
    [theme.breakpoints.down("sm")]: {
      // A short's page ends 40px below "View all".
      padding: $short ? "32px 0 40px" : "32px 0 80px",
    },
  }),
)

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

export const VideoShareSection = styled("div")<{ $short?: boolean }>(
  ({ $short }) => ({
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: "8px",
    marginBottom: "24px",
    [theme.breakpoints.down("sm")]: $short
      ? // A short's metadata, then 24px to the full-width Share button and
        // 24px on to the player.
        { rowGap: "24px", marginTop: "8px", marginBottom: "24px" }
      : { marginBottom: "16px" },
  }),
)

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
    // Beside a short's player: 16px medium, spaced by its column. 14px on
    // phones.
    ...($short && {
      ...theme.typography.subtitle1,
      lineHeight: "24px",
      margin: 0,
      [theme.breakpoints.down("sm")]: {
        ...theme.typography.body2,
        lineHeight: "22px",
        margin: 0,
      },
    }),
  }),
)

// ── Video short: the player beside "About this video" ──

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
 * The player (360px wide, so 640px tall) 64px from "About this video", which
 * fills the rest of the row; 32px on tablets. Below tablet width they stack.
 */
export const ShortBody = styled.div(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  [theme.breakpoints.up("md")]: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: "64px",
  },
  [theme.breakpoints.between("md", "lg")]: {
    gap: "32px",
  },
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
  flex: 1,
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  padding: "32px 0",
  [theme.breakpoints.down("md")]: {
    padding: 0,
  },
  [theme.breakpoints.down("sm")]: {
    gap: "12px",
  },
}))

/** "About this video", followed by a rule to the column's edge. */
export const AboutHeading = styled.h2(({ theme }) => ({
  ...theme.typography.body3,
  margin: 0,
  fontWeight: theme.typography.fontWeightBold,
  color: theme.custom.colors.silverGrayDark,
  textTransform: "uppercase",
  letterSpacing: "1.92px",
  lineHeight: "150%",
  display: "flex",
  alignItems: "center",
  gap: "16px",
  "&::after": {
    content: '""',
    flex: 1,
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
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
 * On phones, a shorts playlist's "More from" starts 32px below the
 * description, under a rule across the whole screen. Inside the section, so
 * the rule only shows when there are cards under it.
 */
export const ShortsMoreFrom = styled.div(({ theme }) => ({
  [theme.breakpoints.down("sm")]: {
    marginTop: "32px",
    marginInline: "-16px",
    padding: "0 16px",
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  },
}))

/**
 * A shorts playlist's "More from" label: 56px below the short (40px below
 * the rule on phones), 24px above the cards.
 */
export const ShortsMoreFromTitle = styled(MoreFromTitle)(({ theme }) => ({
  padding: "56px 0 24px",
  [theme.breakpoints.down("sm")]: {
    padding: "40px 0 24px",
  },
}))

/** "View all in <playlist> →", 48px below the cards; centered on phones. */
export const ShortsSeeAllLink = styled(Link)(({ theme }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  marginTop: "48px",
  ...theme.typography.subtitle1,
  lineHeight: "150%",
  color: theme.custom.colors.red,
  textDecoration: "none",
  "&:hover": { textDecoration: "underline" },
  svg: {
    width: "16px",
    height: "16px",
    color: theme.custom.colors.darkRed,
  },
  [theme.breakpoints.down("sm")]: {
    display: "flex",
    width: "fit-content",
    marginTop: "40px",
    marginInline: "auto",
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
