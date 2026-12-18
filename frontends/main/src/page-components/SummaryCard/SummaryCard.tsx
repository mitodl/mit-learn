import React, { useId } from "react"
import { default as NextImage } from "next/image"
import classnames from "classnames"
import { RiPlayFill } from "@remixicon/react"
import { VisuallyHidden } from "@mitodl/smoot-design"
import { LinkAdapter, Skeleton, styled } from "ol-components"
import type { PushUrl } from "ol-components"
import {
  DEFAULT_RESOURCE_IMG,
  LocalDate,
  useImageWithFallback,
} from "ol-utilities"

type HeadingLevel = 1 | 2 | 3 | 4 | 5 | 6

type Detail = {
  label: string
  value: React.ReactNode
}

/** What fills the card's picture slot. */
type Visual =
  | {
      kind: "image"
      src: string | null
      /** The media plays: the card draws a play button over it. */
      playable?: boolean
    }
  | { kind: "date"; date: string }
  | { kind: "icon"; icon: React.ReactNode }
  | { kind: "text"; label?: string; value: string }

type Badge = {
  text: string
  icon?: React.ReactNode
  /** A filled badge, for what a learner pays for, such as a certificate. */
  strong?: boolean
}

type Price = {
  amount: string
  badges?: Badge[]
  /** A dark price panel, for paid offerings. Only `priceStyle="panel"` shows it. */
  emphasis?: "subtle" | "strong"
}

/**
 * A button on the card. Its label says its state ("Bookmark" or
 * "Bookmarked"), not `aria-pressed`: pressing it opens a dialog rather than
 * flipping that state.
 */
type CardAction = {
  /** The button's accessible name. */
  label: string
  icon: React.ReactNode
  /** The action is in effect, e.g. the item is saved. Colours the icon. */
  filled?: boolean
  /** The button opens a dialog or menu. */
  popup?: "dialog" | "menu"
  onClick: React.MouseEventHandler<HTMLButtonElement>
}

/**
 * What the card shows. An adapter builds it from a learning resource, an
 * event, or anything else. Leaving a field out removes its part of the card.
 */
type SummaryCardContent = {
  title: string
  /** Leave out when the thing has no page to visit; the title is then text. */
  href?: string
  /** A short label above the title: "Course", "Event", "Video". */
  eyebrow?: string
  /** One supporting line: a description, a parent course, an author. */
  subtitle?: string
  details?: Detail[]
  visual?: Visual
  /** Leave out for things that have no price, such as learning materials. */
  price?: Price
  actions?: CardAction[]
  lang?: string
}

type Layout = "large" | "medium" | "row-compact" | "row-adaptive"
type Surface = "light" | "dark"
type PriceStyle = "panel" | "inline"
type DetailsStyle = "labelled" | "inline"
type Frame = "box" | "none"

/** "auto" is a row from 600px of container width, vertical below that. */
type Orientation = "vertical" | "horizontal" | "auto"
/** The scale of the type, picture and spacing. */
type Size = "sm" | "md" | "lg"

/**
 * Each layout is an arrangement at one scale. In Figma's terms:
 * - large: "Large"
 * - medium: "Medium 1st"
 * - row-adaptive: "Medium 2nd" and "Large / Date First"
 * - row-compact: "Compact", light, dark and date first
 */
const LAYOUTS: Record<Layout, { orientation: Orientation; size: Size }> = {
  large: { orientation: "vertical", size: "lg" },
  medium: { orientation: "vertical", size: "md" },
  "row-compact": { orientation: "horizontal", size: "sm" },
  "row-adaptive": { orientation: "auto", size: "md" },
}

/** How the card is laid out. None of these change what the card shows. */
type SummaryCardLayout = {
  /**
   * - "large", "medium": vertical cards, the picture on top and text below.
   * - "row-compact": the small, dense row card, the picture on the left and
   *   text to its right.
   * - "row-adaptive": a row card once its container is 600px wide, and a
   *   "medium" card below that. It follows the container, not the viewport,
   *   because search results sit beside a filter sidebar.
   */
  layout: Layout
  /**
   * "box" draws a border, background and corners, with padding inside them.
   * "none" draws none and has no side padding, so the text lines up with
   * whatever the card sits in, such as a section heading above a list. The
   * space around a card is its parent's, and so are dividers between cards.
   */
  frame?: Frame
  /**
   * The card's background, and its text colors to match. An unframed card has
   * no background, so this is the background it sits on.
   */
  surface?: Surface
  /** The price as a line beside the actions, or in its own panel. */
  priceStyle?: PriceStyle
  /**
   * "Starts: Anytime  Format: Online", or "Anytime · Online". The labels
   * stay in the markup either way, so assistive technology reads them.
   * Defaults to "inline" for "row-compact" and "labelled" otherwise.
   */
  detailsStyle?: DetailsStyle
  headingLevel: HeadingLevel
}

type SummaryCardProps = SummaryCardContent &
  SummaryCardLayout & {
    pushUrl?: PushUrl
    onLinkClick?: React.MouseEventHandler<HTMLAnchorElement>
    /** For placing the card. Its inside is styled only through props. */
    className?: string
  }

/** Present on the root, so parts can react to the card being hovered. */
const ROOT_CLASS = "MitSummaryCard"
const CARD_HOVER = `.${ROOT_CLASS}:hover &`
const CONTAINER = "summary-card"
/** Where a "row-adaptive" card becomes a row. */
const WIDE = `@container ${CONTAINER} (min-width: 600px)`

/** The width of a row card's picture column. */
const ROW_VISUAL_WIDTH: Record<Size, number> = { sm: 60, md: 220, lg: 220 }
const PANEL_WIDTH = 168

/** Spacing from the Figma components, by scale. */
const SPACING: Record<
  Size,
  {
    /** Side padding of a framed card. */
    gutter: number
    /** Top and bottom padding of a vertical card's text. */
    block: number
    /** Between the heading block, the details and the price. */
    sectionGap: number
    /** Between a row card's picture and its text. */
    columnGap: number
  }
> = {
  lg: { gutter: 24, block: 24, sectionGap: 16, columnGap: 24 },
  md: { gutter: 16, block: 12, sectionGap: 12, columnGap: 24 },
  sm: { gutter: 16, block: 16, sectionGap: 8, columnGap: 16 },
}

/** Lines a title may take before it is cut off, in every layout. */
const TITLE_LINES = 2

/** Where the price goes, or "none" when there is no price. */
type PricePlacement = PriceStyle | "none"

/**
 * The text's grid: a column for the text, one for the actions, and on a row
 * card with a panel, one for the panel. A row card's panel runs down the
 * right; elsewhere the price sits below the details, and without a price the
 * actions sit beside the details. A card with no actions has no actions
 * column, so no gap is spent on it.
 */
const bodyGrid = (
  orientation: "vertical" | "horizontal",
  price: PricePlacement,
  hasActions: boolean,
) => {
  const panelBeside = orientation === "horizontal" && price === "panel"
  let columns = ["minmax(0, 1fr)", "auto"]
  let rows: string[][]
  if (panelBeside) {
    columns.push(`${PANEL_WIDTH}px`)
    rows = [
      ["head", ".", "price"],
      ["details", "actions", "price"],
    ]
  } else {
    rows = [
      ["head", "head"],
      ["details", price === "inline" ? "details" : "actions"],
    ]
    if (price === "inline") rows.push(["price", "actions"])
    if (price === "panel") rows.push(["price", "price"])
  }
  if (!hasActions) {
    columns = columns.filter((_, i) => i !== 1)
    rows = rows.map((row) => row.filter((_, i) => i !== 1))
  }
  return {
    gridTemplateAreas: rows.map((row) => `"${row.join(" ")}"`).join(" "),
    gridTemplateColumns: columns.join(" "),
    gridTemplateRows: panelBeside
      ? // The last row takes the slack, so a row card's details sit at its
        // bottom, level with the bottom of its picture.
        "auto 1fr"
      : orientation === "vertical"
        ? // The heading takes the slack, so in a row of stretched cards the
          // details and prices line up whether a title takes one line or two.
          "1fr"
        : "auto",
    padding:
      orientation === "vertical" ? "var(--card-block) var(--card-gutter)" : 0,
  }
}

type RootProps = {
  orientation: Orientation
  size: Size
  frame: Frame
  surface: Surface
  hasVisual: boolean
}

const ROOT_PROPS = new Set([
  "orientation",
  "size",
  "frame",
  "surface",
  "hasVisual",
])

const Root = styled("article", {
  shouldForwardProp: (prop) => !ROOT_PROPS.has(prop),
})<RootProps>(({ theme, orientation, size, frame, surface, hasVisual }) => {
  const { colors } = theme.custom
  const dark = surface === "dark"
  const row = {
    gridTemplateColumns: hasVisual
      ? `${ROW_VISUAL_WIDTH[size]}px minmax(0, 1fr)`
      : "minmax(0, 1fr)",
    gridTemplateRows: "auto",
    columnGap: `${SPACING[size].columnGap}px`,
    padding: "16px var(--card-gutter)",
  }
  return [
    {
      "--card-bg": dark ? colors.darkGray2 : colors.white,
      "--card-ink": dark ? colors.white : colors.darkGray2,
      "--card-muted": dark ? colors.silverGrayLight : colors.silverGrayDark,
      /** What the muted label darkens to when the card is hovered. */
      "--card-strong": dark ? colors.white : colors.black,
      "--card-rule": dark ? colors.darkGray1 : colors.lightGray2,
      "--card-hover": dark ? colors.white : colors.red,
      /** The card's side padding. */
      "--card-gutter": frame === "box" ? `${SPACING[size].gutter}px` : "0px",
      /** A vertical card's padding above and below its text. */
      "--card-block": `${SPACING[size].block}px`,
      position: "relative",
      display: "grid",
      // When a parent stretches the card, as a carousel does to even out
      // heights, the text takes the extra room.
      gridTemplateRows: hasVisual ? "auto 1fr" : "1fr",
      color: "var(--card-ink)",
      overflowWrap: "break-word",
    },
    frame === "box" && {
      backgroundColor: "var(--card-bg)",
      border: "1px solid var(--card-rule)",
      borderRadius: size === "sm" ? "4px" : "8px",
      overflow: "hidden",
    },
    orientation === "horizontal" && row,
    orientation === "auto" && { [WIDE]: row },
  ]
})

/**
 * "row-adaptive" cards query their own width, so they need a container around
 * them; the card itself can't be both the container and the thing that
 * changes. It takes the card's `className`, and as a grid it stretches the
 * card to any height that sets.
 */
const AutoContainer = styled.div({
  containerType: "inline-size",
  containerName: CONTAINER,
  display: "grid",
})

const VisualFrame = styled("div", {
  shouldForwardProp: (prop) => prop !== "size" && prop !== "orientation",
})<{ size: Size; orientation: Orientation }>(({ theme, size, orientation }) => {
  const sideways =
    size === "sm"
      ? {
          alignSelf: "start",
          width: "60px",
          height: "60px",
          aspectRatio: "auto",
          borderRadius: "4px",
        }
      : {
          alignSelf: "stretch",
          height: "auto",
          minHeight: "120px",
          aspectRatio: "auto",
          borderRadius: "4px",
        }
  return [
    {
      position: "relative",
      overflow: "hidden",
      backgroundColor: theme.custom.colors.lightGray1,
      width: "100%",
    },
    // A "large" picture fills what the text leaves of Figma's 680 x 652 card.
    size === "lg" && { aspectRatio: "680 / 412" },
    size === "md" && { height: "160px" },
    size === "sm" && { aspectRatio: "190 / 110" },
    orientation === "horizontal" && sideways,
    orientation === "auto" && { [WIDE]: sideways },
  ]
})

const Image = styled(NextImage)({
  display: "block",
  width: "100%",
  height: "100%",
  objectFit: "cover",
})

const PLAY_BUTTON: Record<
  Size,
  { box: number; icon: number; background: string }
> = {
  lg: { box: 92, icon: 44, background: "rgb(255 255 255 / 25%)" },
  md: { box: 48, icon: 24, background: "rgb(255 255 255 / 40%)" },
  sm: { box: 24, icon: 16, background: "rgb(255 255 255 / 25%)" },
}

const PlayButton = styled("span", {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: Size }>(({ theme, size }) => ({
  position: "absolute",
  top: "50%",
  left: "50%",
  transform: "translate(-50%, -50%)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: `${PLAY_BUTTON[size].box}px`,
  height: `${PLAY_BUTTON[size].box}px`,
  borderRadius: "50%",
  backgroundColor: PLAY_BUTTON[size].background,
  color: theme.custom.colors.black,
  svg: {
    width: `${PLAY_BUTTON[size].icon}px`,
    height: `${PLAY_BUTTON[size].icon}px`,
  },
}))

/**
 * A compact tile stacks the month over the day; a larger one sets the day
 * beside the month and year.
 */
const DateTile = styled("time", {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: Size }>(({ theme, size }) => {
  const { colors } = theme.custom
  const compact = size === "sm"
  return {
    display: "flex",
    flexDirection: compact ? "column" : "row",
    alignItems: "center",
    justifyContent: "center",
    gap: compact ? 0 : "8px",
    height: "100%",
    backgroundColor: compact ? colors.lightGray1 : colors.lightGray0,
    color: colors.mitRed,
    ".day": {
      ...(compact ? theme.typography.h5 : theme.typography.h3),
      color: compact ? colors.black : colors.mitRed,
      order: compact ? 2 : 0,
    },
    ".month": {
      ...theme.typography.subtitle3,
      display: "flex",
      flexDirection: "column",
      marginBottom: compact ? "-4px" : 0,
    },
  }
})

const Placeholder = styled.div(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  alignItems: "center",
  justifyContent: "center",
  gap: "4px",
  height: "100%",
  padding: "12px",
  textAlign: "center",
  color: theme.custom.colors.darkGray2,
  "> svg": { width: "32px", height: "32px" },
}))

const PlaceholderLabel = styled.span(({ theme }) => ({
  ...theme.typography.body3,
  color: theme.custom.colors.silverGrayDark,
}))

const PlaceholderValue = styled.span(({ theme }) => ({
  ...theme.typography.subtitle2,
}))

const BODY_PROPS = new Set(["size", "orientation", "price", "hasActions"])

const Body = styled("div", {
  shouldForwardProp: (prop) => !BODY_PROPS.has(prop),
})<{
  size: Size
  orientation: Orientation
  price: PricePlacement
  hasActions: boolean
}>(({ size, orientation, price, hasActions }) => [
  {
    display: "grid",
    alignContent: "start",
    rowGap: `${SPACING[size].sectionGap}px`,
    columnGap: "16px",
    minWidth: 0,
  },
  orientation === "horizontal" && bodyGrid("horizontal", price, hasActions),
  orientation !== "horizontal" && bodyGrid("vertical", price, hasActions),
  // A row card's sections are further apart than a vertical card's.
  orientation === "auto" && {
    [WIDE]: { ...bodyGrid("horizontal", price, hasActions), rowGap: "16px" },
  },
])

const Head = styled.div({
  gridArea: "head",
  display: "flex",
  flexDirection: "column",
  gap: "4px",
  minWidth: 0,
})

const Eyebrow = styled("span", {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: Size }>(({ theme, size }) => ({
  ...(size === "sm" ? theme.typography.subtitle3 : theme.typography.body3),
  color: "var(--card-muted)",
  // As in Figma's hover states: the label darkens, its weight unchanged.
  [CARD_HOVER]: { color: "var(--card-strong)" },
}))

const TITLE_TYPE = {
  lg: "h4",
  md: "h5",
  sm: "subtitle1",
} as const

/**
 * The heading at a given level. Styled components drop `as` when they filter
 * their props, so the level picks the element here.
 */
const HeadingTag: React.FC<
  React.HTMLAttributes<HTMLHeadingElement> & { level: HeadingLevel }
> = ({ level, ...props }) => React.createElement(`h${level}`, props)

/** Hover colours a linked heading, which the link inherits. */
const Heading = styled(HeadingTag, {
  shouldForwardProp: (prop) => prop !== "size" && prop !== "linked",
})<{ size: Size; linked: boolean }>(({ theme, size, linked }) => ({
  ...theme.typography[TITLE_TYPE[size]],
  ...(size === "sm" && { lineHeight: 1.5 }),
  margin: 0,
  color: "var(--card-ink)",
  ...(linked && {
    [CARD_HOVER]: { color: "var(--card-hover)", textDecoration: "underline" },
  }),
}))

/**
 * The title clamps, not the heading: `overflow: hidden` on the heading would
 * clip the link's focus ring.
 */
const titleClamp = {
  display: "-webkit-box",
  WebkitBoxOrient: "vertical",
  WebkitLineClamp: TITLE_LINES,
  overflow: "hidden",
} as const

/** Its `::after` stretches over the card, so the whole card is its target. */
const TitleLink = styled(LinkAdapter)({
  ...titleClamp,
  color: "inherit",
  textDecoration: "none",
  "&::after": { content: '""', position: "absolute", inset: 0 },
})

/** The title of a card with no `href`. */
const TitleText = styled.span(titleClamp)

const SUBTITLE_TYPE = {
  lg: "body1Loose",
  md: "body2",
  sm: "body3",
} as const

const Subtitle = styled("span", {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: Size }>(({ theme, size }) => ({
  ...theme.typography[SUBTITLE_TYPE[size]],
  // The larger sizes set the description in the title's ink, a step apart.
  color: size === "sm" ? "var(--card-muted)" : "var(--card-ink)",
  paddingTop: size === "sm" ? 0 : "4px",
  display: "-webkit-box",
  WebkitBoxOrient: "vertical",
  WebkitLineClamp: 2,
  overflow: "hidden",
}))

const Details = styled("dl", {
  shouldForwardProp: (prop) => prop !== "size" && prop !== "variant",
})<{ size: Size; variant: DetailsStyle }>(({ theme, size, variant }) => [
  {
    ...(size === "sm" ? theme.typography.body3 : theme.typography.body2),
    gridArea: "details",
    alignSelf: "end",
    display: "flex",
    flexWrap: "wrap",
    gap: variant === "inline" ? "0" : "4px 16px",
    margin: 0,
    color: variant === "inline" ? "var(--card-muted)" : "var(--card-ink)",
    "> div": { display: "flex", gap: "4px", minWidth: 0 },
    "dt, dd": { margin: 0 },
    dt: { color: "var(--card-muted)" },
  },
  variant === "inline" && {
    // The separator is decoration: the empty alt text keeps it out of what
    // assistive technology reads.
    "> div + div::before": { content: '"·" / ""', margin: "0 6px" },
  },
])

const PriceLine = styled.div({
  gridArea: "price",
  alignSelf: "center",
  minWidth: 0,
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: "8px",
})

const Amount = styled.span(({ theme }) => ({
  ...theme.typography.subtitle2,
  color: "var(--card-ink)",
}))

const BadgeChip = styled("span", {
  shouldForwardProp: (prop) => prop !== "strong" && prop !== "surface",
})<{ strong?: boolean; surface: Surface }>(({ theme, strong, surface }) => {
  const { colors } = theme.custom
  const dark = surface === "dark"
  // A strong badge inverts the surface: dark on a light card, light on a
  // dark one.
  const look = strong
    ? dark
      ? { bg: colors.white, border: colors.lightGray2, ink: colors.darkGray2 }
      : { bg: colors.darkGray2, border: colors.darkGray2, ink: colors.white }
    : dark
      ? {
          bg: "transparent",
          border: colors.darkGray1,
          ink: colors.silverGrayLight,
        }
      : {
          bg: colors.white,
          border: colors.lightGray2,
          ink: colors.silverGrayDark,
        }
  return {
    ...theme.typography.subtitle3,
    display: "inline-flex",
    alignItems: "center",
    gap: "4px",
    padding: "3px 8px",
    // A long badge, such as a credential with a price range, wraps rather
    // than running past the card's edge.
    boxSizing: "border-box",
    maxWidth: "100%",
    overflowWrap: "anywhere",
    border: `1px solid ${look.border}`,
    borderRadius: "4px",
    backgroundColor: look.bg,
    color: look.ink,
    "&:has(svg)": { paddingLeft: "6px" },
    svg: { width: "12px", height: "12px", flexShrink: 0 },
  }
})

const PricePanel = styled("div", {
  shouldForwardProp: (prop) =>
    prop !== "emphasis" && prop !== "surface" && prop !== "orientation",
})<{ emphasis: Price["emphasis"]; surface: Surface; orientation: Orientation }>(
  ({ theme, emphasis, surface, orientation }) => {
    const { colors } = theme.custom
    const strong = emphasis === "strong"
    return [
      {
        gridArea: "price",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        gap: "4px",
        padding: "12px 16px",
        borderRadius: "4px",
        backgroundColor: strong
          ? surface === "dark"
            ? colors.darkGray1
            : colors.darkGray2
          : surface === "dark"
            ? colors.darkGray1
            : colors.lightGray0,
        color: strong || surface === "dark" ? colors.white : colors.darkGray2,
        ".amount": { ...theme.typography.subtitle1, lineHeight: 1.5 },
        ".line": {
          ...theme.typography.subtitle2,
          display: "flex",
          gap: "4px",
          color: strong ? colors.silverGrayLight : "var(--card-muted)",
          svg: {
            width: "18px",
            height: "18px",
            flexShrink: 0,
            marginTop: "-1px",
          },
        },
      },
      // Below a vertical card's text, the panel runs edge to edge.
      orientation !== "horizontal" && {
        margin: "0 calc(-1 * var(--card-gutter)) calc(-1 * var(--card-block))",
        borderRadius: 0,
      },
      orientation === "auto" && { [WIDE]: { margin: 0, borderRadius: "4px" } },
    ]
  },
)

/** Above the title link's stretched `::after`, so clicks reach the buttons. */
const Actions = styled.div({
  gridArea: "actions",
  alignSelf: "end",
  justifySelf: "end",
  position: "relative",
  zIndex: 1,
  display: "flex",
  gap: "8px",
  // The buttons are larger than their icons; these keep the icons level with
  // the price and flush with the text's right edge.
  margin: "-5px -5px -5px 0",
})

const ActionButton = styled("button", {
  shouldForwardProp: (prop) => prop !== "filled",
})<{ filled?: boolean }>(({ filled }) => ({
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "28px",
  height: "28px",
  padding: 0,
  border: "none",
  borderRadius: "50%",
  backgroundColor: "transparent",
  cursor: "pointer",
  color: filled ? "var(--card-hover)" : "var(--card-ink)",
  svg: { width: "18px", height: "18px" },
  "&:hover": { color: "var(--card-hover)" },
  // Red on light cards and white on dark ones: red on a dark card is too
  // faint for a focus ring (2.1:1, where WCAG asks 3:1).
  "&:focus-visible": {
    outline: "2px solid var(--card-hover)",
    outlineOffset: "1px",
  },
}))

/**
 * The picture's width, for choosing which image to download. A row's picture
 * has a fixed width. An adaptive card's picture is never wider than 600px:
 * from that container width it becomes a 220px column, and below it the whole
 * card is narrower. `sizes` can't see the container, so on a wide screen a
 * narrow adaptive card may still download the 600px image.
 */
const IMAGE_SIZES: Record<Orientation, (size: Size) => string> = {
  horizontal: (size) => `${ROW_VISUAL_WIDTH[size]}px`,
  auto: () => "(max-width: 600px) 100vw, 600px",
  vertical: () => "(max-width: 680px) 100vw, 680px",
}

const VisualContent: React.FC<{
  visual: Visual
  size: Size
  orientation: Orientation
  dateId: string
}> = ({ visual, size, orientation, dateId }) => {
  const image = useImageWithFallback(
    visual.kind === "image" ? visual.src : null,
    DEFAULT_RESOURCE_IMG,
  )
  switch (visual.kind) {
    case "date":
      return (
        <DateTile id={dateId} dateTime={visual.date} size={size}>
          <span className="day">
            <LocalDate date={visual.date} format="DD" />
          </span>
          <span className="month">
            {/* Spans, not bare text: adjacent text in a flex column joins
                into one line. */}
            <span>
              <LocalDate date={visual.date} format="MMM" />
            </span>
            {size !== "sm" && (
              <span>
                <LocalDate date={visual.date} format="YYYY" />
              </span>
            )}
          </span>
        </DateTile>
      )
    case "icon":
      return <Placeholder aria-hidden>{visual.icon}</Placeholder>
    case "text":
      return (
        <Placeholder>
          {visual.label && <PlaceholderLabel>{visual.label}</PlaceholderLabel>}
          <PlaceholderValue>{visual.value}</PlaceholderValue>
        </Placeholder>
      )
    case "image":
      return (
        <>
          <Image
            src={image.src}
            unoptimized={image.unoptimized}
            onError={image.onError}
            alt=""
            width={680}
            height={412}
            sizes={IMAGE_SIZES[orientation](size)}
          />
          {visual.playable && (
            <PlayButton size={size} aria-hidden>
              <RiPlayFill />
            </PlayButton>
          )}
        </>
      )
  }
}

/**
 * One card for learning resources, events and anything else. Content props
 * say what it shows; layout props say how, and never change what is shown.
 *
 * The title link's description is built from the parts the card renders: the
 * date, eyebrow, subtitle, details and price, in that order. Anything added to
 * those parts joins it.
 */
const SummaryCard: React.FC<SummaryCardProps> = ({
  title,
  href,
  eyebrow,
  subtitle,
  details = [],
  visual,
  price,
  actions = [],
  lang,
  layout,
  frame = "box",
  surface = "light",
  priceStyle = "inline",
  detailsStyle,
  headingLevel,
  pushUrl,
  onLinkClick,
  className,
}) => {
  const { orientation, size } = LAYOUTS[layout]
  const dateId = useId()
  const eyebrowId = useId()
  const subtitleId = useId()
  const detailsId = useId()
  const priceId = useId()
  const detailsVariant = detailsStyle ?? (size === "sm" ? "inline" : "labelled")
  const pricePlacement: PricePlacement = price ? priceStyle : "none"

  const describedBy = [
    visual?.kind === "date" && dateId,
    eyebrow && eyebrowId,
    subtitle && subtitleId,
    details.length > 0 && detailsId,
    price && priceId,
  ]
    .filter(Boolean)
    .join(" ")

  const badges = price?.badges ?? []
  const card = (
    <Root
      className={classnames(ROOT_CLASS, orientation !== "auto" && className)}
      orientation={orientation}
      size={size}
      frame={frame}
      surface={surface}
      hasVisual={!!visual}
    >
      {visual && (
        <VisualFrame size={size} orientation={orientation}>
          <VisualContent
            visual={visual}
            size={size}
            orientation={orientation}
            dateId={dateId}
          />
        </VisualFrame>
      )}
      <Body
        size={size}
        orientation={orientation}
        price={pricePlacement}
        hasActions={actions.length > 0}
      >
        <Head>
          {eyebrow && (
            <Eyebrow id={eyebrowId} size={size}>
              {eyebrow}
            </Eyebrow>
          )}
          <Heading
            level={headingLevel}
            size={size}
            lang={lang}
            linked={href !== undefined}
          >
            {href === undefined ? (
              <TitleText>{title}</TitleText>
            ) : (
              <TitleLink
                href={href}
                pushUrl={pushUrl}
                onClick={onLinkClick}
                aria-describedby={describedBy || undefined}
              >
                {title}
              </TitleLink>
            )}
          </Heading>
          {subtitle && (
            <Subtitle id={subtitleId} size={size}>
              {subtitle}
            </Subtitle>
          )}
        </Head>
        {details.length > 0 && (
          <Details id={detailsId} size={size} variant={detailsVariant}>
            {details.map(({ label, value }) => (
              <div key={label}>
                {detailsVariant === "inline" ? (
                  <VisuallyHidden as="dt">{label}:</VisuallyHidden>
                ) : (
                  <dt>{label}:</dt>
                )}
                <dd>{value}</dd>
              </div>
            ))}
          </Details>
        )}
        {price && priceStyle === "inline" && (
          <PriceLine id={priceId}>
            {price.amount && <Amount>{price.amount}</Amount>}
            {badges.map((badge) => (
              <BadgeChip
                key={badge.text}
                strong={badge.strong}
                surface={surface}
              >
                {badge.icon}
                {badge.text}
              </BadgeChip>
            ))}
          </PriceLine>
        )}
        {price && priceStyle === "panel" && (
          <PricePanel
            id={priceId}
            emphasis={price.emphasis}
            surface={surface}
            orientation={orientation}
          >
            {price.amount && <span className="amount">{price.amount}</span>}
            {badges.map((badge) => (
              <span className="line" key={badge.text}>
                {badge.icon}
                <span>{badge.text}</span>
              </span>
            ))}
          </PricePanel>
        )}
        {actions.length > 0 && (
          <Actions>
            {actions.map((action, index) => (
              <ActionButton
                // Not the label: it changes with state, and a new key remounts
                // the button, dropping its focus.
                key={index}
                type="button"
                aria-label={action.label}
                aria-haspopup={action.popup}
                filled={action.filled}
                onClick={action.onClick}
              >
                {action.icon}
              </ActionButton>
            ))}
          </Actions>
        )}
      </Body>
    </Root>
  )
  return orientation === "auto" ? (
    <AutoContainer className={className}>{card}</AutoContainer>
  ) : (
    card
  )
}

/** A placeholder the shape of a loading card, in the same layouts. */
const SummaryCardSkeleton: React.FC<
  Pick<SummaryCardLayout, "layout" | "frame" | "surface"> & {
    className?: string
  }
> = ({ layout, frame = "box", surface = "light", className }) => {
  const { orientation, size } = LAYOUTS[layout]
  const card = (
    <Root
      className={classnames(ROOT_CLASS, orientation !== "auto" && className)}
      orientation={orientation}
      size={size}
      frame={frame}
      surface={surface}
      hasVisual
      aria-busy="true"
    >
      <VisualFrame size={size} orientation={orientation}>
        <Skeleton variant="rectangular" width="100%" height="100%" />
      </VisualFrame>
      <Body
        size={size}
        orientation={orientation}
        price="none"
        hasActions={false}
      >
        <Head>
          <Skeleton variant="text" width="30%" />
          <Skeleton variant="text" width="80%" />
        </Head>
        <Skeleton variant="text" width="50%" sx={{ gridArea: "details" }} />
      </Body>
    </Root>
  )
  return orientation === "auto" ? (
    <AutoContainer className={className}>{card}</AutoContainer>
  ) : (
    card
  )
}

export { SummaryCard, SummaryCardSkeleton, LAYOUTS }
export type {
  Badge,
  CardAction,
  Detail,
  DetailsStyle,
  Frame,
  HeadingLevel,
  Layout,
  Price,
  PriceStyle,
  SummaryCardContent,
  SummaryCardLayout,
  SummaryCardProps,
  Surface,
  Visual,
}
