import React from "react"
import type { Meta, StoryObj } from "@storybook/nextjs-vite"
import { RiAwardLine, RiBookmarkFill, RiBookmarkLine } from "@remixicon/react"
import { styled } from "ol-components"
import { DEFAULT_RESOURCE_IMG } from "ol-utilities"
import { SummaryCard, SummaryCardSkeleton } from "./SummaryCard"
import type {
  CardAction,
  Layout,
  Price,
  SummaryCardContent,
  SummaryCardLayout,
  SummaryCardProps,
} from "./SummaryCard"

const bookmark = (title: string, saved = false): CardAction => ({
  label: saved ? `Bookmarked: ${title}` : `Bookmark: ${title}`,
  icon: saved ? <RiBookmarkFill aria-hidden /> : <RiBookmarkLine aria-hidden />,
  filled: saved,
  popup: "dialog",
  onClick: () => {},
})

const FREE: Price = {
  amount: "Free",
  badges: [{ text: "Open license" }],
  emphasis: "subtle",
}
const PAID: Price = {
  amount: "$3,750",
  badges: [
    {
      text: "Professional Certificate",
      icon: <RiAwardLine aria-hidden />,
      strong: true,
    },
  ],
  emphasis: "strong",
}
const FREE_TO_AUDIT: Price = { ...FREE, amount: "Free to audit" }

const TITLE = "Supply Chain Analytics and Design"

/** Content with every part, as the Figma components show by default. */
const full = (price: Price = FREE): SummaryCardContent => ({
  title: TITLE,
  href: "#",
  eyebrow: "Course",
  subtitle: "Learn the models and tools behind global supply chains.",
  details: [
    { label: "Starts", value: "Anytime" },
    { label: "Format", value: "Online" },
  ],
  visual: { kind: "image", src: DEFAULT_RESOURCE_IMG, playable: true },
  price,
  actions: [bookmark(TITLE)],
})

const DATE = "2026-10-27T15:00:00Z"

const meta: Meta<SummaryCardProps> = {
  title: "smoot-design/Cards/SummaryCard",
  component: SummaryCard,
  args: { ...full(), layout: "large", headingLevel: 3 },
  argTypes: {
    layout: {
      control: "select",
      options: ["large", "medium", "row-compact", "row-adaptive"],
    },
    frame: { control: "inline-radio", options: ["box", "none"] },
    surface: { control: "inline-radio", options: ["light", "dark"] },
    priceStyle: { control: "inline-radio", options: ["inline", "panel"] },
    detailsStyle: {
      control: "inline-radio",
      options: [undefined, "labelled", "inline"],
    },
  },
}

export default meta

type Story = StoryObj<SummaryCardProps>

export const Playground: Story = {
  decorators: [
    (Story) => (
      <div style={{ maxWidth: "680px" }}>
        <Story />
      </div>
    ),
  ],
}

const Gallery = styled.div(({ theme }) => ({
  display: "grid",
  gap: "40px",
  padding: "24px",
  backgroundColor: theme.custom.colors.lightGray1,
  h2: { ...theme.typography.h5, margin: "0 0 12px" },
  p: { ...theme.typography.body2, margin: "0 0 12px" },
}))

/** Two cards side by side, at about Figma's 680px where there is room. */
const Pair = styled("div", {
  shouldForwardProp: (prop) => prop !== "wide",
})<{ wide?: boolean }>(({ wide }) => ({
  display: "grid",
  gridTemplateColumns: wide
    ? "minmax(0, 900px)"
    : "repeat(auto-fit, minmax(min(100%, 560px), 680px))",
  gap: "24px",
  alignItems: "start",
}))

const DarkSurface = styled.div(({ theme }) => ({
  backgroundColor: theme.custom.colors.darkGray2,
  padding: "0 16px",
}))

const WhiteSurface = styled.div(({ theme }) => ({
  backgroundColor: theme.custom.colors.white,
  padding: "0 16px",
}))

type Variant = {
  name: string
  note: string
  layout: SummaryCardLayout
  content: (price: Price) => SummaryCardContent
  prices: [Price, Price]
  /** Figma draws this one 900px wide, one card to a row. */
  wide?: boolean
  Surface?: React.FC<{ children: React.ReactNode }>
}

/** The seven cards on Figma's "Cards" page, free and paid. */
const VARIANTS: Variant[] = [
  {
    name: "Large",
    note: 'layout="large"',
    layout: { layout: "large", headingLevel: 3 },
    content: full,
    prices: [FREE, PAID],
  },
  {
    name: "Medium 1st",
    note: 'layout="medium"',
    layout: { layout: "medium", headingLevel: 3 },
    content: full,
    prices: [FREE, PAID],
  },
  {
    name: "Medium 2nd",
    note: 'layout="row-adaptive"; a "medium" card below 600px of container width',
    layout: { layout: "row-adaptive", headingLevel: 3 },
    content: full,
    prices: [FREE, PAID],
  },
  {
    name: "Compact / Light",
    note: 'layout="row-compact" frame="none"; the list draws the dividers',
    layout: { layout: "row-compact", frame: "none", headingLevel: 3 },
    content: (price) => ({ ...full(price), details: undefined }),
    prices: [FREE, PAID],
    Surface: WhiteSurface,
  },
  {
    name: "Compact / Dark",
    note: 'layout="row-compact" frame="none" surface="dark"',
    layout: {
      layout: "row-compact",
      frame: "none",
      surface: "dark",
      headingLevel: 3,
    },
    content: (price) => ({ ...full(price), details: undefined }),
    prices: [FREE, PAID],
    Surface: DarkSurface,
  },
  {
    name: "Compact / Date First",
    note: 'layout="row-compact" frame="none", visual={{ kind: "date" }}',
    layout: { layout: "row-compact", frame: "none", headingLevel: 3 },
    content: (price) => ({
      ...full(price),
      details: undefined,
      visual: { kind: "date", date: DATE },
    }),
    prices: [FREE, PAID],
    Surface: WhiteSurface,
  },
  {
    name: "Large / Date First",
    note: 'layout="row-adaptive" priceStyle="panel", visual={{ kind: "date" }}',
    layout: { layout: "row-adaptive", priceStyle: "panel", headingLevel: 3 },
    content: (price) => ({
      ...full(price),
      subtitle: undefined,
      details: [
        { label: "Starts", value: "Anytime" },
        { label: "Format", value: "In person - 3 days" },
      ],
      visual: { kind: "date", date: DATE },
    }),
    prices: [FREE_TO_AUDIT, PAID],
    wide: true,
  },
]

const Passthrough: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <>{children}</>
)

/** Each Figma variant, free on the left and paid on the right. */
export const FigmaVariants: Story = {
  render: () => (
    <Gallery>
      {VARIANTS.map(
        ({
          name,
          note,
          layout,
          content,
          prices,
          wide,
          Surface = Passthrough,
        }) => (
          <section key={name}>
            <h2>{name}</h2>
            <p>
              <code>{note}</code>
            </p>
            <Pair wide={wide}>
              {prices.map((price) => (
                <Surface key={price.amount}>
                  <SummaryCard {...content(price)} {...layout} />
                </Surface>
              ))}
            </Pair>
          </section>
        ),
      )}
    </Gallery>
  ),
}

/**
 * Figma's visibility properties: a card shows only the parts its content
 * has. Leaving a field out removes that part, in any layout.
 */
export const MissingParts: Story = {
  render: () => {
    const layouts: Layout[] = ["large", "medium", "row-adaptive", "row-compact"]
    const cases: [string, Partial<SummaryCardContent>][] = [
      ["Learning material: no price", { price: undefined }],
      [
        "No metadata or price",
        { details: undefined, price: undefined, subtitle: undefined },
      ],
      [
        "Event: date, no price or bookmark",
        {
          eyebrow: "Event",
          visual: { kind: "date", date: DATE },
          price: undefined,
          actions: undefined,
        },
      ],
      ["No picture", { visual: undefined }],
    ]
    return (
      <Gallery>
        {cases.map(([label, change]) => (
          <section key={label}>
            <h2>{label}</h2>
            <Pair>
              {layouts.map((layout) => (
                <SummaryCard
                  key={layout}
                  {...full()}
                  {...change}
                  layout={layout}
                  headingLevel={3}
                />
              ))}
            </Pair>
          </section>
        ))}
      </Gallery>
    )
  },
}

/** "row-adaptive" follows its container: a row from 600px, medium below. */
export const AdaptiveWidths: Story = {
  render: () => (
    <Gallery>
      {[900, 600, 599, 340].map((width) => (
        <section key={width} style={{ width }}>
          <h2>{width}px</h2>
          <SummaryCard {...full(PAID)} layout="row-adaptive" headingLevel={3} />
        </section>
      ))}
    </Gallery>
  ),
}

/** Three cards in a row, stretched to the tallest, as a carousel lays them out. */
const Row = styled.div({
  display: "grid",
  gridTemplateColumns: "repeat(3, 300px)",
  gap: "24px",
  "> *": { height: "100%" },
})

const LONG_TITLE =
  "Data, Economics, and Design of Policy: Foundations of Development Economics"

const MICROMASTERS: Price = {
  amount: "$1,250 – $3,500",
  badges: [
    {
      text: "MicroMasters Credential: $1,250 – $3,500",
      icon: <RiAwardLine aria-hidden />,
      strong: true,
    },
  ],
  emphasis: "strong",
}

/**
 * Content that strains the layout: titles of one and two lines side by side,
 * cards with no actions, and a credential with a price range.
 */
export const LongContent: Story = {
  render: () => (
    <Gallery>
      <section>
        <h2>One- and two-line titles in a row</h2>
        <p>The details and prices line up across the row.</p>
        <Row>
          <SummaryCard
            {...full()}
            title="Ethics"
            layout="medium"
            headingLevel={3}
          />
          <SummaryCard
            {...full(PAID)}
            title={LONG_TITLE}
            layout="medium"
            headingLevel={3}
          />
          <SummaryCard
            {...full()}
            title="Supply Chain Analytics"
            layout="medium"
            headingLevel={3}
          />
        </Row>
      </section>
      <section>
        <h2>No actions</h2>
        <p>
          Without actions, the text and price take the card&rsquo;s full width.
        </p>
        <Pair>
          {(["medium", "row-adaptive", "row-compact"] as const).map(
            (layout) => (
              <SummaryCard
                key={layout}
                {...full(PAID)}
                title={LONG_TITLE}
                actions={undefined}
                layout={layout}
                headingLevel={3}
              />
            ),
          )}
        </Pair>
      </section>
      <section style={{ width: 340 }}>
        <h2>A credential with a price range, at 340px</h2>
        <p>The badge wraps inside the card.</p>
        <SummaryCard
          {...full(MICROMASTERS)}
          title={LONG_TITLE}
          details={undefined}
          layout="row-compact"
          headingLevel={3}
        />
      </section>
    </Gallery>
  ),
}

export const Skeletons: Story = {
  render: () => (
    <Gallery>
      <Pair>
        <SummaryCardSkeleton layout="large" />
        <SummaryCardSkeleton layout="medium" />
      </Pair>
      <SummaryCardSkeleton layout="row-adaptive" />
      <SummaryCardSkeleton layout="row-compact" />
    </Gallery>
  ),
}
