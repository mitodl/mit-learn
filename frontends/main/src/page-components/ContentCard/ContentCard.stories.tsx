import React from "react"
import type { Meta, StoryObj } from "@storybook/nextjs-vite"
import {
  ArgTypes,
  Description,
  Stories,
  Title,
} from "@storybook/addon-docs/blocks"
import {
  RiAwardLine,
  RiBookmarkFill,
  RiBookmarkLine,
  RiFileCopy2Line,
  RiMenuAddLine,
  RiShareLine,
} from "@remixicon/react"
import { styled } from "ol-components"
import { DEFAULT_RESOURCE_IMG } from "ol-utilities"
import { learningResources, newsEvents } from "api/test-utils/factories"
import type { EventFeedItem } from "api/v0"
import { ContentCard } from "./ContentCard"
import type {
  CardAction,
  ContentCardContent,
  ContentCardLayout,
  ContentCardProps,
  Detail,
  Price,
  Visual,
} from "./ContentCard"
import { eventContent, learningResourceContent } from "./contentCardAdapters"

const IMAGE = DEFAULT_RESOURCE_IMG

const save = (title: string, saved = false): CardAction => ({
  label: saved ? `Saved: ${title}` : `Save: ${title}`,
  icon: saved ? <RiBookmarkFill aria-hidden /> : <RiBookmarkLine aria-hidden />,
  pressed: saved,
  popup: "dialog",
  onClick: () => {},
})
const addToPath = (title: string): CardAction => ({
  label: `Add to learning path: ${title}`,
  icon: <RiMenuAddLine aria-hidden />,
  popup: "dialog",
  onClick: () => {},
})
const share = (title: string): CardAction => ({
  label: `Share: ${title}`,
  icon: <RiShareLine aria-hidden />,
  popup: "menu",
  onClick: () => {},
})

/** Sample content. Titles are from the Figma pages; prices and dates are examples. */
const SAMPLES = {
  paidCourse: {
    title: "Supply Chain Management",
    href: "#",
    eyebrow: "Program",
    subtitle: "From MITx MicroMasters",
    details: [
      { label: "Starts", value: "Feb 8, 2027" },
      { label: "Duration", value: "5 courses + exam" },
      { label: "Format", value: "Online" },
    ],
    visual: { kind: "image", src: IMAGE },
    price: {
      amount: "$1,525",
      badges: [
        { text: "MicroMasters® credential", icon: <RiAwardLine aria-hidden /> },
      ],
      emphasis: "strong",
    },
    actions: [save("Supply Chain Management")],
  },
  freeCourse: {
    title: "Linear Algebra",
    href: "#",
    eyebrow: "Course",
    subtitle: "From 18.06 · MIT OpenCourseWare",
    details: [
      { label: "Starts", value: "Anytime" },
      { label: "Format", value: "Online" },
    ],
    visual: { kind: "image", src: IMAGE },
    price: { amount: "Free", badges: [{ text: "Open license" }] },
    actions: [save("Linear Algebra", true)],
  },
  upcomingCourse: {
    title: "Introduction to Mechanics",
    href: "#",
    eyebrow: "Course",
    details: [
      { label: "Duration", value: "4 weeks" },
      { label: "Format", value: "Online" },
      { label: "Pace", value: "Instructor-paced" },
    ],
    visual: { kind: "date", date: "2027-02-02T14:00:00Z" },
    price: {
      amount: "Free",
      badges: [{ text: "Certificate: $49", icon: <RiAwardLine aria-hidden /> }],
    },
    actions: [save("Introduction to Mechanics")],
  },
  video: {
    title: "How to Speak",
    href: "#",
    eyebrow: "Video",
    subtitle: "Patrick Winston",
    details: [{ label: "Length", value: "1 hr 3 min" }],
    visual: { kind: "image", src: IMAGE, playable: true },
    price: { amount: "Free", badges: [{ text: "Open license" }] },
    actions: [save("How to Speak")],
  },
  event: {
    title: "Future You @ WSJ: The Future of Everything Festival",
    href: "#",
    eyebrow: "Event",
    details: [{ label: "Where", value: "Cambridge, MA" }],
    visual: { kind: "date", date: "2027-01-15T15:00:00Z" },
    actions: [share("Future You @ WSJ")],
  },
  game: {
    title: "HackSnack",
    href: "#",
    eyebrow: "Game",
    subtitle: "Three clues. One hidden code. Can you crack it?",
    details: [{ label: "Play time", value: "2 min" }],
    visual: { kind: "image", src: IMAGE },
    actions: [share("HackSnack")],
  },
} satisfies Record<string, ContentCardContent>

/** Options for the playground's controls, by name. */
const VISUALS: Record<string, Visual | undefined> = {
  Image: { kind: "image", src: IMAGE },
  "Playable image": { kind: "image", src: IMAGE, playable: true },
  Date: { kind: "date", date: "2027-02-02T14:00:00Z" },
  Icon: { kind: "icon", icon: <RiFileCopy2Line /> },
  Text: { kind: "text", label: "Problem Set 3", value: "Eigenvalues" },
  None: undefined,
}
const PRICES: Record<string, Price | undefined> = {
  Paid: SAMPLES.paidCourse.price,
  "Free, open license": SAMPLES.freeCourse.price,
  "Free, paid certificate": SAMPLES.upcomingCourse.price,
  Free: { amount: "Free" },
  None: undefined,
}
const DETAILS: Record<string, Detail[] | undefined> = {
  "Start, duration, format": SAMPLES.paidCourse.details,
  "Start, format": SAMPLES.freeCourse.details,
  Length: SAMPLES.video.details,
  None: undefined,
}
const ACTIONS: Record<string, CardAction[] | undefined> = {
  Save: [save("this card")],
  Saved: [save("this card", true)],
  "Add to path, save": [addToPath("this card"), save("this card")],
  Share: [share("this card")],
  None: undefined,
}

const presetControl = (options: Record<string, unknown>) => ({
  control: "select" as const,
  options: Object.keys(options),
  mapping: options,
})

/**
 * Groups in the props table. "In Figma and code" props have a Figma property
 * that designers set; "Code only" props are developer details. Within
 * each, props say what the card shows (Content), how it is laid out (Layout),
 * or how it is wired into the page (Other).
 */
const content = {
  table: { category: "In Figma and code", subcategory: "Content" },
}
const contentCode = {
  table: { category: "Code only", subcategory: "Content" },
}
const layout = {
  table: { category: "In Figma and code", subcategory: "Layout" },
}
const other = { table: { category: "Code only", subcategory: "Other" } }

const meta: Meta<ContentCardProps> = {
  title: "smoot-design/Cards/ContentCard",
  component: ContentCard,
  tags: ["autodocs"],
  parameters: {
    docs: {
      // Stories sort by name, so the default page would open on the long
      // Cards Doc story before the props table. Lead with the table.
      page: () => (
        <>
          <Title />
          <Description />
          <ArgTypes />
          <Stories />
        </>
      ),
      description: {
        component: [
          "One card for learning resources, events, games and anything else, for the Home, Explore, Learn and Earn pages. A proposal: the props are up for discussion.",
          "",
          "- **Content props** (`title`, `eyebrow`, `subtitle`, `details`, `visual`, `price`, `actions`) say what the card shows. An adapter builds them from a learning resource, an event or a game. Leaving one out removes its part of the card: there are no show/hide switches.",
          "- **Layout props** (`orientation`, `size`, `frame`, `surface`, `priceStyle`, `detailsStyle`) say how the card is laid out. Each does one job, and none changes what is shown.",
          "- A parent controls the card's outside: its width, the space around it, and dividers between cards. Everything inside the card's edge, including its border and padding, comes from the card's own props.",
          "- Names describe the job, not the content that usually fills it: `actions`, not bookmark, because the same buttons can save, share or open a menu.",
          "- A date is a kind of `visual`, not a layout, so any size or orientation can lead with one.",
        ].join("\n"),
      },
    },
  },
  argTypes: {
    title: content,
    href: contentCode,
    eyebrow: content,
    subtitle: content,
    details: { ...presetControl(DETAILS), ...content },
    visual: { ...presetControl(VISUALS), ...content },
    price: { ...presetControl(PRICES), ...content },
    actions: { ...presetControl(ACTIONS), ...content },
    lang: contentCode,
    orientation: {
      control: "inline-radio",
      options: ["vertical", "horizontal", "auto"],
      ...layout,
    },
    size: { control: "inline-radio", options: ["sm", "md", "lg"], ...layout },
    frame: { control: "inline-radio", options: ["box", "none"], ...layout },
    surface: { control: "inline-radio", options: ["light", "dark"], ...layout },
    priceStyle: {
      control: "inline-radio",
      options: ["panel", "inline"],
      ...layout,
    },
    detailsStyle: {
      control: "inline-radio",
      options: ["labelled", "inline"],
      ...layout,
    },
    headingLevel: {
      control: "select",
      options: [1, 2, 3, 4, 5, 6],
      ...other,
    },
    onLinkClick: { action: "click-link", ...other },
    pushUrl: other,
    className: other,
  },
  args: {
    ...SAMPLES.paidCourse,
    orientation: "auto",
    size: "md",
    frame: "box",
    surface: "light",
    priceStyle: "panel",
    headingLevel: 3,
  },
}

export default meta

type Story = StoryObj<ContentCardProps>

const Stage = styled.div<{ dark?: boolean }>(({ theme, dark }) => ({
  padding: "24px",
  backgroundColor: dark
    ? theme.custom.colors.darkGray2
    : theme.custom.colors.lightGray1,
}))

/** Change any prop in the Controls panel. "auto" turns horizontal at 600px: resize the canvas to see it. */
export const Playground: Story = {
  render: (args) => (
    <Stage dark={args.surface === "dark" && args.frame === "none"}>
      <div
        style={{ maxWidth: args.orientation === "vertical" ? 360 : undefined }}
      >
        <ContentCard {...args} />
      </div>
    </Stage>
  ),
}

const WidthReadout = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.silverGrayDark,
  margin: "0 0 12px",
}))

/**
 * Drag the containerWidth slider in the Controls panel. A card with
 * orientation "auto" lays itself out from its own width, so this is the
 * container query at work: it turns horizontal at 600px and wider.
 */
export const ContainerWidth: StoryObj<
  ContentCardProps & { containerWidth: number }
> = {
  argTypes: {
    containerWidth: {
      control: { type: "range", min: 160, max: 1100, step: 10 },
    },
  },
  args: { containerWidth: 560, orientation: "auto" },
  render: ({ containerWidth, ...args }) => (
    <Stage dark={args.surface === "dark" && args.frame === "none"}>
      <WidthReadout>
        Card width: {containerWidth}px.{" "}
        {args.orientation === "auto"
          ? `Horizontal at 600px and wider: now ${containerWidth >= 600 ? "horizontal" : "vertical"}.`
          : `orientation="${args.orientation}" ignores the width; set it to "auto".`}
      </WidthReadout>
      <div style={{ width: containerWidth }}>
        <ContentCard {...args} />
      </div>
    </Stage>
  ),
}

const Section = styled.section({
  display: "flex",
  flexDirection: "column",
  gap: "12px",
  marginBottom: "48px",
})

const SectionTitle = styled.h2(({ theme }) => ({
  ...theme.typography.h4,
  margin: 0,
}))

const FigmaName = styled.span(({ theme }) => ({
  ...theme.typography.subtitle1,
  color: theme.custom.colors.silverGrayDark,
}))

const Note = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.silverGrayDark,
  margin: 0,
  maxWidth: "70ch",
}))

const PropsLine = styled.code(({ theme }) => ({
  ...theme.typography.body3,
  fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
  color: theme.custom.colors.darkGray1,
  alignSelf: "flex-start",
}))

/**
 * A list of unframed cards, as the Home and Explore pages use them. The list
 * draws the box and the dividers; each card pads itself.
 */
const List = styled.ul<{ dark?: boolean; width?: number }>(
  ({ theme, dark, width }) => ({
    listStyle: "none",
    margin: 0,
    padding: 0,
    width,
    maxWidth: "100%",
    backgroundColor: dark
      ? theme.custom.colors.darkGray2
      : theme.custom.colors.white,
    border: `1px solid ${theme.custom.colors.lightGray2}`,
    borderRadius: "8px",
    "> li + li": {
      borderTop: `1px solid ${dark ? theme.custom.colors.darkGray1 : theme.custom.colors.lightGray2}`,
    },
  }),
)

const Row = styled.div({
  display: "flex",
  flexWrap: "wrap",
  gap: "24px",
  alignItems: "flex-start",
})

const layoutText = (layout: Omit<ContentCardLayout, "headingLevel">) =>
  Object.entries(layout)
    .map(([key, value]) => `${key}="${value}"`)
    .join(" ")

/** The same content with details and price left out, as the Figma doc's second example does. */
const trimmed = (
  content: ContentCardContent,
  { keepDetails = false } = {},
): ContentCardContent => ({
  ...content,
  details: keepDetails ? content.details : undefined,
  price: undefined,
})

type DocSection = {
  name: string
  /** The variant's name in Figma. */
  figma: string
  guidance: string
  layout: Omit<ContentCardLayout, "headingLevel">
  cards: ContentCardContent[]
  /** sm cards render in a list, as on the pages. */
  list?: boolean
  width: number
}

const DOC_SECTIONS: DocSection[] = [
  {
    name: "Large vertical",
    figma: "01 Course / Large / Light",
    guidance:
      "Featured content, where the media and details deserve prominence: Explore's top feature, Learn's Featured Courses. The second card leaves out details and price.",
    layout: { orientation: "vertical", size: "lg", priceStyle: "inline" },
    cards: [SAMPLES.freeCourse, trimmed(SAMPLES.video)],
    width: 480,
  },
  {
    name: "Medium vertical",
    figma: "02 Course / Medium / Light",
    guidance:
      "Mostly beside a Large card; also Explore's Watch row. The second card leaves out details and price.",
    layout: { orientation: "vertical", size: "md", priceStyle: "inline" },
    cards: [SAMPLES.freeCourse, trimmed(SAMPLES.freeCourse)],
    width: 320,
  },
  {
    name: "Medium horizontal",
    figma: "Medium-2",
    guidance:
      "Drawn inside Figma's 02 section, beside Large cards on Explore and Learn.",
    layout: { orientation: "horizontal", size: "md", priceStyle: "inline" },
    cards: [SAMPLES.freeCourse],
    width: 640,
  },
  {
    name: "Small horizontal",
    figma: "03 Course / Compact / Light",
    guidance:
      "Dense results, saved items and supporting recommendations: Home's featured rows, Explore's Read list. The second card leaves out the price.",
    layout: {
      orientation: "horizontal",
      size: "sm",
      frame: "none",
      priceStyle: "inline",
    },
    cards: [SAMPLES.freeCourse, trimmed(SAMPLES.video, { keepDetails: true })],
    list: true,
    width: 420,
  },
  {
    name: "Small horizontal, dark surface",
    figma: "04 Course / Compact / Dark",
    guidance:
      "On a dark supporting surface: Home's Earn card, Learn's recommended path. A surface, not a hover or selected state.",
    layout: {
      orientation: "horizontal",
      size: "sm",
      frame: "none",
      surface: "dark",
      priceStyle: "inline",
    },
    cards: [SAMPLES.paidCourse, trimmed(SAMPLES.video, { keepDetails: true })],
    list: true,
    width: 420,
  },
  {
    name: "Small horizontal, led by a date",
    figma: "05 Date First / Compact / Light",
    guidance:
      "Upcoming courses and events: Home's events, Learn's Starting Soon. The date is the card's visual, so this is the Small horizontal layout with different content.",
    layout: {
      orientation: "horizontal",
      size: "sm",
      frame: "none",
      priceStyle: "inline",
    },
    cards: [SAMPLES.upcomingCourse, SAMPLES.event],
    list: true,
    width: 420,
  },
  {
    name: "Medium horizontal, price panel, led by a date",
    figma: "06 Date First-Free / Large / Light",
    guidance:
      "Scheduled offerings with a free or paid price panel. Figma notes this is our existing course card: today's ResourceCardView, horizontal.",
    layout: { orientation: "horizontal", size: "md", priceStyle: "panel" },
    cards: [
      SAMPLES.upcomingCourse,
      { ...SAMPLES.upcomingCourse, price: SAMPLES.paidCourse.price },
    ],
    width: 900,
  },
]

const DocCards: React.FC<{
  layout: DocSection["layout"]
  cards: ContentCardContent[]
  list?: boolean
  width: number
}> = ({ layout, cards, list, width }) => {
  const rendered = cards.map((content, i) => (
    <ContentCard key={i} {...content} {...layout} headingLevel={3} />
  ))
  if (list) {
    return (
      <List dark={layout.surface === "dark"} width={width}>
        {rendered.map((card, i) => (
          <li key={i}>{card}</li>
        ))}
      </List>
    )
  }
  return <Stack style={{ width, maxWidth: "100%" }}>{rendered}</Stack>
}

const FrameExample = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const Stack = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

const DocRow = styled.section(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "minmax(0, 320px) minmax(0, 1fr)",
  gap: "48px",
  padding: "40px 0",
  borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
  [theme.breakpoints.down("md")]: { gridTemplateColumns: "minmax(0, 1fr)" },
}))

const Guidance = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "12px",
})

const DocTitle = styled.h1(({ theme }) => ({
  ...theme.typography.h2,
  margin: 0,
}))

const Table = styled.table(({ theme }) => ({
  ...theme.typography.body2,
  borderCollapse: "collapse",
  maxWidth: "1000px",
  "th, td": {
    textAlign: "left",
    verticalAlign: "top",
    padding: "12px 16px 12px 0",
    borderBottom: `1px solid ${theme.custom.colors.lightGray2}`,
  },
  th: {
    ...theme.typography.subtitle3,
    color: theme.custom.colors.silverGrayDark,
    textTransform: "uppercase",
  },
}))

/** Figma's show/hide settings, and what stands in for each. */
const VISIBILITY: [figma: string, card: React.ReactNode, guidance: string][] = [
  [
    "Description",
    <>
      Leave out <code>subtitle</code>
    </>,
    "Shows or hides the supporting description.",
  ],
  [
    "Bookmark Icons",
    <>
      Leave out <code>actions</code>
    </>,
    "Any buttons, not only bookmarks: save, share, or open a menu.",
  ],
  [
    "Show Price",
    <>
      Leave out <code>price</code>
    </>,
    "Hide the price for learning materials.",
  ],
  [
    "Meta Data",
    <>
      Leave out <code>details</code>
    </>,
    "Shown or hidden as needed.",
  ],
  [
    "Play Icon",
    <>
      <code>visual.playable</code>
    </>,
    "Only when the media can be played.",
  ],
  [
    "Price Free / Price Paid",
    <>
      What <code>price</code> holds
    </>,
    "The amount and badges come from the content, so there is no switch between them.",
  ],
]

/**
 * Figma's "Cards Doc" for the Card Content component, section by section, in
 * ContentCard's terms. Figma's names are in parentheses.
 */
export const CardsDoc: Story = {
  parameters: { layout: "padded" },
  render: () => (
    <>
      <Section>
        <DocTitle>
          ContentCard <FigmaName>(Figma: Card Content)</FigmaName>
        </DocTitle>
        <Note>
          Every combination in Figma&apos;s Cards Doc, each as layout props plus
          content.
        </Note>
      </Section>
      <DocRow>
        <Guidance>
          <SectionTitle>Coverage</SectionTitle>
          <Note>The layout props, and the Figma property each replaces.</Note>
        </Guidance>
        <Table>
          <tbody>
            <tr>
              <td>
                <code>orientation</code>
              </td>
              <td>vertical · horizontal · auto</td>
              <td>(Figma: part of Size)</td>
            </tr>
            <tr>
              <td>
                <code>size</code>
              </td>
              <td>sm · md · lg</td>
              <td>(Figma: Compact · Medium · Large)</td>
            </tr>
            <tr>
              <td>
                <code>frame</code>
              </td>
              <td>box · none</td>
              <td>
                (Figma: no property; copies add or remove borders by hand)
              </td>
            </tr>
            <tr>
              <td>
                <code>surface</code>
              </td>
              <td>light · dark</td>
              <td>(Figma: Color; dark is drawn only for Compact)</td>
            </tr>
            <tr>
              <td>
                <code>priceStyle</code>
              </td>
              <td>inline · panel</td>
              <td>
                (Figma: part of Size; the panel is drawn only for Date First /
                Large)
              </td>
            </tr>
            <tr>
              <td>
                <code>visual</code>
              </td>
              <td>image · date · icon · text</td>
              <td>(Figma: Type, Course · Date First). Content, not layout.</td>
            </tr>
          </tbody>
        </Table>
      </DocRow>
      <DocRow>
        <Guidance>
          <SectionTitle>Visibility</SectionTitle>
          <Note>
            Figma shows and hides parts with switches. A ContentCard shows
            whatever content it is given.
          </Note>
        </Guidance>
        <Table>
          <thead>
            <tr>
              <th>Figma property</th>
              <th>ContentCard</th>
              <th>Usage</th>
            </tr>
          </thead>
          <tbody>
            {VISIBILITY.map(([figma, card, guidance]) => (
              <tr key={figma}>
                <td>{figma}</td>
                <td>{card}</td>
                <td>{guidance}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </DocRow>
      <DocRow>
        <Guidance>
          <SectionTitle>
            Frame <FigmaName>(Figma: borders added by hand)</FigmaName>
          </SectionTitle>
          <Note>
            A framed card draws its own border, background and corners. An
            unframed card draws none and sits on what is behind it. Spacing
            inside the card is the same either way. The parent owns everything
            outside the card: its width, the space around it, and dividers
            between cards.
          </Note>
          <PropsLine>frame=&quot;box&quot; · frame=&quot;none&quot;</PropsLine>
        </Guidance>
        <Stack>
          <FrameExample>
            <Note>
              Unframed cards in a list: the list draws the box and the dividers.
              Home&apos;s Featured lists.
            </Note>
            <DocCards
              layout={{
                orientation: "horizontal",
                size: "sm",
                frame: "none",
                priceStyle: "inline",
              }}
              cards={[SAMPLES.freeCourse, SAMPLES.video]}
              list
              width={420}
            />
          </FrameExample>
          <FrameExample>
            <Note>
              Framed cards on their own, spaced by the parent&apos;s gap.
              Learn&apos;s Bottom cards, Home&apos;s events.
            </Note>
            <DocCards
              layout={{
                orientation: "horizontal",
                size: "sm",
                frame: "box",
                priceStyle: "inline",
              }}
              cards={[SAMPLES.freeCourse, SAMPLES.event]}
              width={420}
            />
          </FrameExample>
          <FrameExample>
            <Note>
              Unframed vertical cards on a dark background. Explore&apos;s News
              &amp; articles.
            </Note>
            <Stage dark>
              <Row>
                {[SAMPLES.video, SAMPLES.freeCourse].map((content) => (
                  <div key={content.title} style={{ width: 280 }}>
                    <ContentCard
                      {...content}
                      orientation="vertical"
                      size="md"
                      frame="none"
                      surface="dark"
                      priceStyle="inline"
                      headingLevel={3}
                    />
                  </div>
                ))}
              </Row>
            </Stage>
          </FrameExample>
        </Stack>
      </DocRow>
      {DOC_SECTIONS.map((section) => (
        <DocRow key={section.name}>
          <Guidance>
            <SectionTitle>
              {section.name} <FigmaName>(Figma: {section.figma})</FigmaName>
            </SectionTitle>
            <Note>{section.guidance}</Note>
            <PropsLine>{layoutText(section.layout)}</PropsLine>
          </Guidance>
          <DocCards {...section} />
        </DocRow>
      ))}
      <DocRow>
        <Guidance>
          <SectionTitle>
            Sample combinations{" "}
            <FigmaName>(Figma: Sample Cards Variation)</FigmaName>
          </SectionTitle>
          <Note>Paid and free, light and dark, side by side.</Note>
        </Guidance>
        <Stack>
          <Row>
            <DocCards
              layout={{
                orientation: "vertical",
                size: "lg",
                priceStyle: "inline",
              }}
              cards={[SAMPLES.paidCourse]}
              width={480}
            />
            <DocCards
              layout={{
                orientation: "vertical",
                size: "md",
                priceStyle: "inline",
              }}
              cards={[SAMPLES.paidCourse]}
              width={320}
            />
          </Row>
          <Row>
            <DocCards
              layout={{
                orientation: "horizontal",
                size: "sm",
                frame: "none",
                priceStyle: "inline",
              }}
              cards={[SAMPLES.freeCourse, SAMPLES.paidCourse]}
              list
              width={420}
            />
            <DocCards
              layout={{
                orientation: "horizontal",
                size: "sm",
                frame: "none",
                surface: "dark",
                priceStyle: "inline",
              }}
              cards={[SAMPLES.freeCourse, SAMPLES.paidCourse]}
              list
              width={420}
            />
            <DocCards
              layout={{
                orientation: "horizontal",
                size: "sm",
                frame: "none",
                priceStyle: "inline",
              }}
              cards={[SAMPLES.game]}
              list
              width={420}
            />
          </Row>
          <Row>
            <DocCards
              layout={{
                orientation: "horizontal",
                size: "sm",
                frame: "none",
                priceStyle: "inline",
              }}
              cards={[
                SAMPLES.upcomingCourse,
                { ...SAMPLES.upcomingCourse, price: SAMPLES.paidCourse.price },
                SAMPLES.event,
              ]}
              list
              width={420}
            />
          </Row>
        </Stack>
      </DocRow>
      <DocRow>
        <Guidance>
          <SectionTitle>
            Medium vertical, price panel{" "}
            <FigmaName>(Figma: Course-Card -V2)</FigmaName>
          </SectionTitle>
          <Note>
            Not in the Cards Doc: today&apos;s vertical ResourceCardView, and
            Figma&apos;s older card, still used on Earn.
          </Note>
          <PropsLine>
            {layoutText({
              orientation: "vertical",
              size: "md",
              priceStyle: "panel",
            })}
          </PropsLine>
        </Guidance>
        <DocCards
          layout={{ orientation: "vertical", size: "md", priceStyle: "panel" }}
          cards={[SAMPLES.paidCourse]}
          width={320}
        />
      </DocRow>
    </>
  ),
}

/** One piece of content in every orientation and size. Layout props never change what is shown. */
export const OneContentEveryLayout: Story = {
  parameters: { layout: "padded" },
  render: () => (
    <>
      <Section>
        <SectionTitle>Horizontal</SectionTitle>
        {(["sm", "md", "lg"] as const).map((size) => (
          <div key={size} style={{ maxWidth: 900 }}>
            <PropsLine>size=&quot;{size}&quot;</PropsLine>
            <ContentCard
              {...SAMPLES.upcomingCourse}
              headingLevel={3}
              orientation="horizontal"
              size={size}
            />
          </div>
        ))}
      </Section>
      <Section>
        <SectionTitle>Vertical</SectionTitle>
        <Row>
          {(["sm", "md", "lg"] as const).map((size) => (
            <div
              key={size}
              style={{ width: { sm: 220, md: 300, lg: 420 }[size] }}
            >
              <PropsLine>size=&quot;{size}&quot;</PropsLine>
              <ContentCard
                {...SAMPLES.upcomingCourse}
                headingLevel={3}
                orientation="vertical"
                size={size}
              />
            </div>
          ))}
        </Row>
      </Section>
      <Section>
        <SectionTitle>priceStyle and detailsStyle</SectionTitle>
        <Row>
          {(["panel", "inline"] as const).flatMap((priceStyle) =>
            (["labelled", "inline"] as const).map((detailsStyle) => (
              <div key={`${priceStyle}-${detailsStyle}`} style={{ width: 300 }}>
                <PropsLine>
                  priceStyle=&quot;{priceStyle}&quot; detailsStyle=&quot;
                  {detailsStyle}&quot;
                </PropsLine>
                <ContentCard
                  {...SAMPLES.upcomingCourse}
                  headingLevel={3}
                  orientation="vertical"
                  size="md"
                  priceStyle={priceStyle}
                  detailsStyle={detailsStyle}
                />
              </div>
            )),
          )}
        </Row>
      </Section>
    </>
  ),
}

/**
 * The same card fed from three sources. A learning resource goes through
 * `learningResourceContent`, which uses the function resource cards use today;
 * an event through `eventContent`; the game is written by hand, since no API
 * serves games yet. The API records come from the test factories, with
 * readable titles in place of their random ones.
 */
export const Sources: Story = {
  parameters: { layout: "padded" },
  render: () => {
    const course = learningResources.course({
      title: "Introduction to Computer Science and Programming in Python",
      resource_category: "Course",
      image: learningResources.image({ url: IMAGE }),
      free: true,
      certification: false,
      license_cc: true,
    })
    const baseEvent = newsEvents.eventItem() as EventFeedItem
    const event: EventFeedItem = {
      ...baseEvent,
      title: "Sustainability Connect 2027",
      event_details: { ...baseEvent.event_details, location: ["Kresge"] },
    }
    const sources: [string, string, ContentCardContent][] = [
      [
        "Learning resource",
        "learningResourceContent(resource)",
        {
          ...learningResourceContent(course),
          actions: [save(course.title)],
        },
      ],
      [
        "Event",
        "eventContent(item)",
        { ...eventContent(event), actions: [share(event.title)] },
      ],
      ["Game", "written by hand", SAMPLES.game],
    ]
    return (
      <Row>
        {sources.map(([name, from, content]) => (
          <Section key={name} style={{ width: 380 }}>
            <SectionTitle>{name}</SectionTitle>
            <PropsLine>{from}</PropsLine>
            <ContentCard
              {...content}
              orientation="horizontal"
              size="sm"
              priceStyle="inline"
              headingLevel={3}
            />
          </Section>
        ))}
      </Row>
    )
  },
}

const OMISSIONS: [
  string,
  string,
  Partial<Record<keyof ContentCardContent, undefined>>,
][] = [
  ["Everything", "", {}],
  ["No price", "Figma: Show Price off", { price: undefined }],
  ["No details", "Figma: Meta Data off", { details: undefined }],
  ["No subtitle", "Figma: Description off", { subtitle: undefined }],
  ["No actions", "Figma: Bookmark Icons off", { actions: undefined }],
  ["No visual", "", { visual: undefined }],
  [
    "Title only",
    "",
    {
      eyebrow: undefined,
      subtitle: undefined,
      details: undefined,
      price: undefined,
      actions: undefined,
      visual: undefined,
    },
  ],
]

/** Figma's show/hide settings are content left out. The card has no switches for them. */
export const MissingParts: Story = {
  parameters: { layout: "padded" },
  args: {
    ...SAMPLES.freeCourse,
    orientation: "vertical",
    size: "md",
    priceStyle: "inline",
  },
  render: (args) => (
    <Row>
      {OMISSIONS.map(([name, figma, omit]) => (
        <div key={name} style={{ width: 260 }}>
          <SectionTitle as="h3" style={{ fontSize: 16 }}>
            {name}
          </SectionTitle>
          <Note>{figma || " "}</Note>
          <ContentCard {...args} {...omit} />
        </div>
      ))}
    </Row>
  ),
}
