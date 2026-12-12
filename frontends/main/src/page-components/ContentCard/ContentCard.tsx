import React, { useId } from "react"
import { default as NextImage } from "next/image"
import classnames from "classnames"
import { RiPlayFill } from "@remixicon/react"
import { VisuallyHidden } from "@mitodl/smoot-design"
import { LinkAdapter, styled } from "ol-components"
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
}

type Price = {
  amount: string
  badges?: Badge[]
  /** How loudly to show the price; "strong" for paid offerings. */
  emphasis?: "subtle" | "strong"
}

type CardAction = {
  /** The button's accessible name. */
  label: string
  icon: React.ReactNode
  /** The action is in effect, e.g. the item is already saved. */
  pressed?: boolean
  /** The button opens a dialog or menu. */
  popup?: "dialog" | "menu"
  onClick: React.MouseEventHandler<HTMLButtonElement>
}

/**
 * What the card shows. An adapter builds it from a learning resource, an
 * event, a game, or anything else. Leaving a field out removes its part of
 * the card.
 */
type ContentCardContent = {
  title: string
  href: string
  /** A short label above the title: "Course", "Event", "Game". */
  eyebrow?: string
  /** One supporting line: a parent course, an author, a teaser. */
  subtitle?: string
  details?: Detail[]
  visual?: Visual
  /** Leave out for things that have no price. */
  price?: Price
  actions?: CardAction[]
  lang?: string
}

type Layout = "medium" | "large" | "row-compact" | "row-adaptive"
type Surface = "light" | "dark"
type PriceStyle = "panel" | "inline"
type DetailsStyle = "labelled" | "inline"
type Frame = "box" | "none"

/** "auto" is a row from 600px of container width, vertical below that. */
type Orientation = "vertical" | "horizontal" | "auto"
/** The scale of the type, picture and padding. */
type Size = "sm" | "md" | "lg"

/**
 * Each layout is an arrangement at one scale. Padding and gaps depend on both,
 * so the card offers these four rather than every pairing.
 */
const LAYOUTS: Record<Layout, { orientation: Orientation; size: Size }> = {
  medium: { orientation: "vertical", size: "md" },
  large: { orientation: "vertical", size: "lg" },
  "row-compact": { orientation: "horizontal", size: "sm" },
  "row-adaptive": { orientation: "auto", size: "md" },
}

/** How the card is laid out. None of these change what the card shows. */
type ContentCardLayout = {
  /**
   * - "medium", "large": vertical cards, the picture on top and text below.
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
  /** The price in its own panel, or as a line in the footer. */
  priceStyle?: PriceStyle
  /**
   * "Starts: Anytime  Format: Online", or "Anytime · Online". The labels
   * stay in the markup either way, so assistive technology reads them.
   * Defaults to "inline" for "row-compact" and "labelled" otherwise.
   */
  detailsStyle?: DetailsStyle
  headingLevel: HeadingLevel
}

type ContentCardProps = ContentCardContent &
  ContentCardLayout & {
    pushUrl?: PushUrl
    onLinkClick?: React.MouseEventHandler<HTMLAnchorElement>
    className?: string
  }

/** Present on the root, so parts can react to the card being hovered. */
const HOVER_CLASS = "MitContentCard"
const CARD_HOVER = `.${HOVER_CLASS}:hover &`
const CONTAINER = "content-card"
/** Where a "row-adaptive" card becomes a row. */
const WIDE = `@container ${CONTAINER} (min-width: 600px)`

const VISUAL_WIDTH: Record<Size, number> = { sm: 60, md: 190, lg: 248 }
const VISUAL_HEIGHT: Record<Size, number> = { sm: 60, md: 120, lg: 156 }
const PANEL_WIDTH = 168

/** Where the price goes, or "none" when there is no price. */
type PricePlacement = PriceStyle | "none"
type GridKey = `${"vertical" | "horizontal"}-${PricePlacement}`

/**
 * Areas, outer to inner: the picture, the heading block, the details, the
 * price and the actions. One DOM order serves every layout. Without a price,
 * the actions sit beside the details rather than on a row of their own.
 */
const AREAS: Record<GridKey, string> = {
  "vertical-inline":
    '"visual visual" "head head" "details details" "price actions"',
  "vertical-panel":
    '"visual visual" "head head" "details actions" "price price"',
  "vertical-none": '"visual visual" "head head" "details actions"',
  "horizontal-inline":
    '"visual head head" "visual details details" "visual price actions"',
  "horizontal-panel": '"visual head head price" "visual details actions price"',
  "horizontal-none": '"visual head head" "visual details actions"',
}

const ROWS: Record<GridKey, string> = {
  "vertical-inline": "auto auto 1fr auto",
  "vertical-panel": "auto auto 1fr auto",
  "vertical-none": "auto auto 1fr",
  "horizontal-inline": "auto auto 1fr",
  "horizontal-panel": "auto 1fr",
  "horizontal-none": "auto 1fr",
}

const horizontalGrid = (size: Size, price: PricePlacement) => ({
  gridTemplateAreas: AREAS[`horizontal-${price}`],
  gridTemplateColumns:
    price === "panel"
      ? `${VISUAL_WIDTH[size]}px minmax(0, 1fr) auto ${PANEL_WIDTH}px`
      : `${VISUAL_WIDTH[size]}px minmax(0, 1fr) auto`,
  gridTemplateRows: ROWS[`horizontal-${price}`],
  columnGap: size === "sm" ? "16px" : "20px",
  padding: `${size === "sm" ? "12px" : "16px"} var(--card-gutter)`,
})

type RootProps = {
  orientation: Orientation
  size: Size
  frame: Frame
  surface: Surface
  priceStyle: PricePlacement
}

const ROOT_PROPS = new Set([
  "orientation",
  "size",
  "frame",
  "surface",
  "priceStyle",
])

const Root = styled("article", {
  shouldForwardProp: (prop) => !ROOT_PROPS.has(prop),
})<RootProps>(({ theme, orientation, size, frame, surface, priceStyle }) => {
  const { colors } = theme.custom
  const dark = surface === "dark"
  const vertical = {
    gridTemplateAreas: AREAS[`vertical-${priceStyle}`],
    gridTemplateColumns: "minmax(0, 1fr) auto",
    gridTemplateRows: ROWS[`vertical-${priceStyle}`],
  }
  return [
    {
      "--card-bg": dark ? colors.darkGray2 : colors.white,
      "--card-ink": dark ? colors.white : colors.darkGray2,
      "--card-muted": dark ? colors.silverGrayLight : colors.silverGrayDark,
      "--card-rule": dark ? colors.darkGray1 : colors.lightGray2,
      "--card-hover": dark ? colors.white : colors.red,
      /** The card's side padding. */
      "--card-gutter": frame === "box" ? "16px" : "0px",
      position: "relative",
      display: "grid",
      color: "var(--card-ink)",
      overflowWrap: "break-word",
      ...(frame === "box" && {
        backgroundColor: "var(--card-bg)",
        border: "1px solid var(--card-rule)",
        borderRadius: "4px",
        overflow: "hidden",
        [`&.${HOVER_CLASS}:hover`]: {
          boxShadow: "0 4px 12px rgb(33 35 38 / 8%)",
        },
      }),
    },
    orientation === "horizontal" ? horizontalGrid(size, priceStyle) : vertical,
    orientation === "auto" && { [WIDE]: horizontalGrid(size, priceStyle) },
  ]
})

/**
 * "row-adaptive" cards query their own width, so they need a container around them;
 * the card itself can't be both the container and the thing that changes.
 */
const AutoContainer = styled.div({
  containerType: "inline-size",
  containerName: CONTAINER,
})

const VisualFrame = styled("div", {
  shouldForwardProp: (prop) => prop !== "size" && prop !== "orientation",
})<{ size: Size; orientation: Orientation }>(({ theme, size, orientation }) => {
  const sideways = {
    alignSelf: "start",
    width: `${VISUAL_WIDTH[size]}px`,
    height: `${VISUAL_HEIGHT[size]}px`,
    aspectRatio: "auto",
    borderRadius: "4px",
  }
  return [
    {
      gridArea: "visual",
      position: "relative",
      overflow: "hidden",
      backgroundColor: theme.custom.colors.lightGray1,
      width: "100%",
      aspectRatio: { sm: "190 / 110", md: "343 / 166", lg: "16 / 9" }[size],
    },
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
  width: size === "sm" ? "24px" : "48px",
  height: size === "sm" ? "24px" : "48px",
  borderRadius: "50%",
  backgroundColor:
    size === "sm" ? "rgb(255 255 255 / 25%)" : "rgb(255 255 255 / 85%)",
  color: size === "sm" ? theme.custom.colors.white : theme.custom.colors.black,
  svg: { width: size === "sm" ? "16px" : "24px", height: "auto" },
}))

const DateTile = styled("time", {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: Size }>(({ theme, size }) => ({
  display: "flex",
  flexDirection: size === "sm" ? "column" : "row",
  alignItems: "center",
  justifyContent: "center",
  gap: size === "sm" ? 0 : "8px",
  height: "100%",
  color: theme.custom.colors.mitRed,
  ".day": {
    ...(size === "sm" ? theme.typography.h5 : theme.typography.h2),
    order: size === "sm" ? 2 : 0,
  },
  ".month": {
    ...theme.typography.subtitle3,
    display: "flex",
    flexDirection: "column",
  },
}))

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

/** Side padding for parts of a vertical card; a horizontal card pads its root. */
const inset = (orientation: Orientation) => {
  const v = { paddingInline: "var(--card-gutter)" }
  if (orientation === "vertical") return v
  if (orientation === "horizontal") return {}
  return { ...v, [WIDE]: { paddingInline: 0 } }
}

const Head = styled("div", {
  shouldForwardProp: (prop) => prop !== "size" && prop !== "orientation",
})<{ size: Size; orientation: Orientation }>(({ size, orientation }) => ({
  gridArea: "head",
  paddingTop:
    orientation === "horizontal" ? 0 : size === "sm" ? "12px" : "16px",
  ...inset(orientation),
  ...(orientation === "auto" && {
    [WIDE]: { paddingTop: 0, paddingInline: 0 },
  }),
}))

const Eyebrow = styled.span(({ theme }) => ({
  ...theme.typography.body3,
  display: "block",
  color: "var(--card-muted)",
}))

/** Hover colours the heading, which the link inherits. */
const Heading = styled("h2", {
  shouldForwardProp: (prop) => prop !== "size",
})<{ size: Size }>(({ theme, size }) => ({
  ...(size === "lg" ? theme.typography.h5 : theme.typography.subtitle1),
  lineHeight: 1.4,
  margin: "2px 0 0",
  color: "var(--card-ink)",
  [CARD_HOVER]: { color: "var(--card-hover)", textDecoration: "underline" },
}))

/**
 * The link clamps, not the heading: `overflow: hidden` on the heading would
 * clip the link's focus ring. Its `::after` stretches over the card, so the
 * whole card is the link's target.
 */
const TitleLink = styled(LinkAdapter, {
  shouldForwardProp: (prop) => prop !== "lines",
})<{ lines: number }>(({ lines }) => ({
  color: "inherit",
  textDecoration: "none",
  display: "-webkit-box",
  WebkitBoxOrient: "vertical",
  WebkitLineClamp: lines,
  overflow: "hidden",
  "&::after": { content: '""', position: "absolute", inset: 0 },
}))

const Subtitle = styled.span(({ theme }) => ({
  ...theme.typography.body3,
  marginTop: "4px",
  color: "var(--card-muted)",
  display: "-webkit-box",
  WebkitBoxOrient: "vertical",
  WebkitLineClamp: 2,
  overflow: "hidden",
}))

const Details = styled("dl", {
  shouldForwardProp: (prop) => prop !== "orientation" && prop !== "variant",
})<{ orientation: Orientation; variant: DetailsStyle }>(
  ({ theme, orientation, variant }) => [
    {
      ...theme.typography.body3,
      gridArea: "details",
      alignSelf: "start",
      display: "flex",
      flexWrap: "wrap",
      gap: variant === "inline" ? "0" : "4px 12px",
      margin: "8px 0 0",
      color: variant === "inline" ? "var(--card-muted)" : "var(--card-ink)",
      ...inset(orientation),
      "> div": { display: "flex", gap: "4px", minWidth: 0 },
      "dt, dd": { margin: 0 },
      dt: { color: "var(--card-muted)" },
    },
    variant === "inline" && {
      // The separator is decoration: the empty alt text keeps it out of
      // what assistive technology reads.
      "> div + div::before": { content: '"·" / ""', margin: "0 6px" },
    },
  ],
)

const PriceLine = styled("div", {
  shouldForwardProp: (prop) => prop !== "size" && prop !== "orientation",
})<{ size: Size; orientation: Orientation }>(({ size, orientation }) => ({
  gridArea: "price",
  alignSelf: "end",
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: "8px",
  paddingTop: size === "sm" ? "8px" : "12px",
  paddingBottom:
    orientation === "horizontal" ? 0 : size === "sm" ? "12px" : "16px",
  ...inset(orientation),
  ...(orientation === "auto" && {
    [WIDE]: { paddingBottom: 0, paddingInline: 0 },
  }),
}))

const Amount = styled.span(({ theme }) => ({
  ...theme.typography.subtitle2,
}))

const BadgeChip = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  display: "inline-flex",
  alignItems: "center",
  gap: "4px",
  padding: "3px 8px",
  whiteSpace: "nowrap",
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "4px",
  backgroundColor: theme.custom.colors.white,
  color: theme.custom.colors.darkGray2,
  svg: { width: "12px", height: "12px", flexShrink: 0 },
}))

const PricePanel = styled("div", {
  shouldForwardProp: (prop) =>
    prop !== "orientation" && prop !== "emphasis" && prop !== "surface",
})<{ orientation: Orientation; emphasis: Price["emphasis"]; surface: Surface }>(
  ({ theme, orientation, emphasis, surface }) => {
    const { colors } = theme.custom
    const strong = emphasis === "strong"
    const sideways = {
      borderTop: "none",
      borderRadius: "4px",
      alignSelf: "stretch",
      justifyContent: "center",
    }
    return [
      {
        gridArea: "price",
        display: "flex",
        flexDirection: "column",
        gap: "4px",
        padding: "12px 16px",
        backgroundColor: strong
          ? surface === "dark"
            ? colors.darkGray1
            : colors.darkGray2
          : surface === "dark"
            ? colors.darkGray1
            : colors.lightGray0,
        color: strong || surface === "dark" ? colors.white : colors.darkGray2,
        borderTop: strong ? undefined : "1px solid var(--card-rule)",
        ".amount": { ...theme.typography.subtitle1 },
        ".line": {
          ...theme.typography.body2,
          display: "flex",
          gap: "4px",
          color: strong ? colors.silverGrayLight : "var(--card-muted)",
          svg: {
            width: "16px",
            height: "16px",
            flexShrink: 0,
            marginTop: "2px",
          },
        },
      },
      orientation === "horizontal" && sideways,
      orientation === "auto" && { [WIDE]: sideways },
    ]
  },
)

/** Above the title link's stretched `::after`, so clicks reach the buttons. */
const Actions = styled("div", {
  shouldForwardProp: (prop) => prop !== "size" && prop !== "orientation",
})<{ size: Size; orientation: Orientation }>(({ size, orientation }) => ({
  gridArea: "actions",
  alignSelf: "end",
  justifySelf: "end",
  position: "relative",
  zIndex: 1,
  display: "flex",
  gap: "8px",
  paddingTop: size === "sm" ? "8px" : "12px",
  paddingBottom:
    orientation === "horizontal" ? 0 : size === "sm" ? "8px" : "12px",
  // The buttons have space around their icons, so a framed card sets them
  // 4px further out than its text.
  paddingRight:
    orientation === "horizontal" ? 0 : "max(0px, var(--card-gutter) - 4px)",
  ...(orientation === "auto" && {
    [WIDE]: { paddingBottom: 0, paddingRight: 0 },
  }),
}))

const ActionButton = styled("button", {
  shouldForwardProp: (prop) => prop !== "pressed",
})<{ pressed?: boolean }>(({ theme, pressed }) => ({
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "32px",
  height: "32px",
  padding: 0,
  border: "none",
  borderRadius: "50%",
  backgroundColor: "transparent",
  cursor: "pointer",
  color: pressed ? "var(--card-hover)" : "var(--card-ink)",
  svg: { width: "18px", height: "18px" },
  "&:hover": { color: "var(--card-hover)" },
  "&:focus-visible": {
    outline: `2px solid ${theme.custom.colors.red}`,
    outlineOffset: "1px",
  },
}))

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
    case "image": {
      const sideways = orientation === "horizontal"
      return (
        <>
          <Image
            src={image.src}
            unoptimized={image.unoptimized}
            onError={image.onError}
            alt=""
            width={600}
            height={290}
            sizes={
              sideways
                ? `${VISUAL_WIDTH[size]}px`
                : "(max-width: 600px) 100vw, 600px"
            }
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
}

/**
 * One card for learning resources, events, games and anything else. Content
 * props say what it shows; layout props say how, and never change what is
 * shown.
 *
 * The title link's description is built from the parts the card renders: the
 * date, eyebrow, subtitle, details and price, in that order. Anything added to
 * those parts joins it.
 */
const ContentCard: React.FC<ContentCardProps> = ({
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
  priceStyle = "panel",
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
      className={classnames(HOVER_CLASS, className)}
      orientation={orientation}
      size={size}
      frame={frame}
      surface={surface}
      priceStyle={price ? priceStyle : "none"}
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
      <Head size={size} orientation={orientation}>
        {eyebrow && <Eyebrow id={eyebrowId}>{eyebrow}</Eyebrow>}
        <Heading as={`h${headingLevel}`} size={size} lang={lang}>
          <TitleLink
            href={href}
            pushUrl={pushUrl}
            onClick={onLinkClick}
            aria-describedby={describedBy || undefined}
            lines={size === "sm" ? 1 : 2}
          >
            {title}
          </TitleLink>
        </Heading>
        {subtitle && <Subtitle id={subtitleId}>{subtitle}</Subtitle>}
      </Head>
      {details.length > 0 && (
        <Details
          id={detailsId}
          orientation={orientation}
          variant={detailsVariant}
        >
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
        <PriceLine id={priceId} size={size} orientation={orientation}>
          <Amount>{price.amount}</Amount>
          {badges.map((badge) => (
            <BadgeChip key={badge.text}>
              {badge.icon}
              {badge.text}
            </BadgeChip>
          ))}
        </PriceLine>
      )}
      {price && priceStyle === "panel" && (
        <PricePanel
          id={priceId}
          orientation={orientation}
          emphasis={price.emphasis}
          surface={surface}
        >
          <span className="amount">{price.amount}</span>
          {badges.map((badge) => (
            <span className="line" key={badge.text}>
              {badge.icon}
              <span>{badge.text}</span>
            </span>
          ))}
        </PricePanel>
      )}
      {actions.length > 0 && (
        <Actions size={size} orientation={orientation}>
          {actions.map((action, index) => (
            <ActionButton
              // Not the label: it changes with state, and a new key remounts
              // the button, dropping its focus.
              key={index}
              type="button"
              aria-label={action.label}
              aria-pressed={action.pressed}
              aria-haspopup={action.popup}
              pressed={action.pressed}
              onClick={action.onClick}
            >
              {action.icon}
            </ActionButton>
          ))}
        </Actions>
      )}
    </Root>
  )
  return orientation === "auto" ? <AutoContainer>{card}</AutoContainer> : card
}

export { ContentCard }
export type {
  Badge,
  CardAction,
  ContentCardContent,
  ContentCardLayout,
  ContentCardProps,
  Detail,
  DetailsStyle,
  HeadingLevel,
  Layout,
  Price,
  PriceStyle,
  Surface,
  Visual,
}
