import React from "react"
import Image from "next/image"
import { styled } from "ol-components"
import { RiAwardLine, RiPlayFill } from "@remixicon/react"
import CtaLink from "./CtaLink"
import { EARN_HREF, EXPLORE_HREF, LEARN_HREF } from "./links"

type FeaturedItem = {
  type: string
  title: string
  /** Duration, author, pace, or format and schedule. */
  detail: string
  image: string
  /** Videos show a play button on their thumbnail. */
  video?: boolean
  price: string
  /** "Open license" for free items; the credential for paid ones. */
  badge: string
}

type Pathway = {
  eyebrow: string
  title: string
  description: string
  items: FeaturedItem[]
  linkLabel: string
  href: string
  /** The Earn card: dark gray, white text. */
  dark?: boolean
}

const IMAGES = "/images/home-redesign"

/**
 * Hard-coded for now, from the design. The items aren't links yet: where
 * they come from (and so where they go) is still to be decided.
 */
const PATHWAYS: Pathway[] = [
  {
    eyebrow: "Explore",
    title: "Free learning materials",
    description:
      "Ideas from MIT teaching and research, in videos, articles, podcasts, and more.",
    items: [
      {
        type: "Video",
        title: "How to Speak",
        detail: "20 min",
        image: `${IMAGES}/explore-how-to-speak.jpg`,
        video: true,
        price: "Free",
        badge: "Open license",
      },
      {
        type: "Textbook",
        title: "Street-Fighting Mathematics",
        detail: "Sanjoy Mahajan",
        image: `${IMAGES}/explore-street-fighting-math.jpg`,
        price: "Free",
        badge: "Open license",
      },
    ],
    linkLabel: "Explore learning materials",
    href: EXPLORE_HREF,
  },
  {
    eyebrow: "Learn",
    title: "Free MIT courses",
    description:
      "Study subjects in depth with free MIT courses, from approachable introductions to rigorous academic materials.",
    items: [
      {
        type: "Course",
        title: "Linear Algebra",
        detail: "Self-paced",
        image: `${IMAGES}/learn-linear-algebra.jpg`,
        price: "Free",
        badge: "Open license",
      },
      {
        type: "Course",
        title: "Introduction to Biology",
        detail: "Instructor-paced",
        image: `${IMAGES}/learn-intro-biology.jpg`,
        price: "Free",
        badge: "Open license",
      },
    ],
    linkLabel: "Browse free courses",
    href: LEARN_HREF,
  },
  {
    eyebrow: "Earn",
    title: "Certificates and credentials",
    description:
      "Build practical expertise and earn an MIT certificate or credential through paid courses and programs.",
    items: [
      {
        type: "Course",
        title: "Supply Chain Management",
        detail: "5 courses + exam · Online",
        image: `${IMAGES}/earn-supply-chain.jpg`,
        price: "$1,525",
        badge: "MicroMasters® credential",
      },
      {
        type: "Course",
        title: "Introduction to Quantum Computing",
        detail: "Starts Feb 8, 2027 · 4 weeks · Online",
        image: `${IMAGES}/earn-quantum-computing.jpg`,
        price: "$1,600",
        badge: "MicroMasters® credential",
      },
    ],
    linkLabel: "Browse certificates and credentials",
    href: EARN_HREF,
    dark: true,
  },
]

const Cards = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
  gap: "24px",
  marginTop: "80px",
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    marginTop: "48px",
  },
}))

/**
 * Colors by card: the Earn card is dark. Set once here, read by the parts
 * below.
 */
const Card = styled.section<{ $dark?: boolean }>(({ theme, $dark }) => {
  const { colors } = theme.custom
  return {
    "--card-bg": $dark ? colors.darkGray2 : colors.white,
    "--card-text": $dark ? colors.white : colors.darkGray2,
    "--card-muted": $dark ? colors.silverGrayLight : colors.silverGrayDark,
    "--card-rule": $dark ? colors.darkGray1 : colors.lightGray2,
    display: "flex",
    flexDirection: "column",
    gap: "24px",
    padding: "32px",
    backgroundColor: "var(--card-bg)",
    border: `1px solid ${colors.lightGray2}`,
    borderRadius: "8px",
    filter: "drop-shadow(0 12px 20px rgba(139, 149, 158, 0.25))",
    [theme.breakpoints.down("sm")]: {
      padding: "24px",
    },
  }
})

const Intro = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "10px",
})

const Eyebrow = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  textTransform: "uppercase",
  color: "var(--card-muted)",
  margin: 0,
}))

const CardTitle = styled.h2(({ theme }) => ({
  ...theme.typography.h4,
  color: "var(--card-text)",
  margin: 0,
}))

/** Three lines tall, so the cards' "Featured" lists line up. */
const Description = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: "var(--card-muted)",
  minHeight: "54px",
  margin: 0,
  [theme.breakpoints.down("md")]: {
    minHeight: 0,
  },
}))

const Featured = styled.div({
  display: "flex",
  flexDirection: "column",
  flex: "1 0 auto",
})

const FeaturedLabel = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  color: "var(--card-muted)",
  paddingBottom: "8px",
  borderBottom: "1px solid var(--card-rule)",
  margin: 0,
}))

const Items = styled.ul({
  listStyle: "none",
  margin: 0,
  padding: 0,
})

const Item = styled.li({
  display: "flex",
  gap: "16px",
  alignItems: "flex-start",
  padding: "16px 0",
  borderBottom: "1px solid var(--card-rule)",
})

const Thumbnail = styled.span({
  position: "relative",
  flexShrink: 0,
  width: "60px",
  height: "60px",
  overflow: "hidden",
  borderRadius: "4px",
})

const PlayIcon = styled.span({
  position: "absolute",
  top: "50%",
  left: "50%",
  transform: "translate(-50%, -50%)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "24px",
  height: "24px",
  borderRadius: "50%",
  backgroundColor: "rgba(255, 255, 255, 0.25)",
  color: "#fff",
  svg: { width: "16px", height: "16px" },
})

const ItemText = styled.div({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const ItemHeading = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "4px",
})

const ItemType = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: "var(--card-muted)",
  margin: 0,
}))

const ItemTitle = styled.h3(({ theme }) => ({
  ...theme.typography.subtitle1,
  lineHeight: 1.5,
  color: "var(--card-text)",
  margin: 0,
  whiteSpace: "nowrap",
  overflow: "hidden",
  textOverflow: "ellipsis",
}))

const ItemDetail = styled.p(({ theme }) => ({
  ...theme.typography.body3,
  color: "var(--card-muted)",
  margin: 0,
}))

const PriceRow = styled.div({
  display: "flex",
  alignItems: "center",
  flexWrap: "wrap",
  gap: "8px",
})

const Price = styled.span(({ theme }) => ({
  ...theme.typography.subtitle2,
  color: "var(--card-text)",
}))

/** White on both card colors. */
const Badge = styled.span<{ $paid?: boolean }>(({ theme, $paid }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "4px",
  padding: $paid ? "4px 8px 4px 6px" : "4px 8px",
  ...theme.typography.subtitle3,
  color: $paid
    ? theme.custom.colors.darkGray2
    : theme.custom.colors.silverGrayDark,
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "4px",
  whiteSpace: "nowrap",
  svg: { width: "12px", height: "12px", flexShrink: 0 },
}))

const LinkRow = styled.div({
  paddingTop: "24px",
})

const PathwayCard: React.FC<{ pathway: Pathway }> = ({ pathway }) => {
  const titleId = `pathway-${pathway.eyebrow.toLowerCase()}`
  return (
    <Card $dark={pathway.dark} aria-labelledby={titleId}>
      <Intro>
        <Eyebrow>{pathway.eyebrow}</Eyebrow>
        <CardTitle id={titleId}>{pathway.title}</CardTitle>
        <Description>{pathway.description}</Description>
      </Intro>
      <Featured>
        <FeaturedLabel>Featured</FeaturedLabel>
        <Items>
          {pathway.items.map((item) => {
            const paid = item.price !== "Free"
            return (
              <Item key={item.title}>
                <Thumbnail>
                  <Image
                    src={item.image}
                    alt=""
                    fill
                    sizes="60px"
                    style={{ objectFit: "cover" }}
                  />
                  {item.video && (
                    <PlayIcon aria-hidden>
                      <RiPlayFill />
                    </PlayIcon>
                  )}
                </Thumbnail>
                <ItemText>
                  <ItemHeading>
                    <ItemType>{item.type}</ItemType>
                    <ItemTitle title={item.title}>{item.title}</ItemTitle>
                    <ItemDetail>{item.detail}</ItemDetail>
                  </ItemHeading>
                  <PriceRow>
                    <Price>{item.price}</Price>
                    <Badge $paid={paid}>
                      {paid && <RiAwardLine aria-hidden />}
                      {item.badge}
                    </Badge>
                  </PriceRow>
                </ItemText>
              </Item>
            )
          })}
        </Items>
        <LinkRow>
          <CtaLink href={pathway.href} light={pathway.dark}>
            {pathway.linkLabel}
          </CtaLink>
        </LinkRow>
      </Featured>
    </Card>
  )
}

/** Explore, Learn and Earn: three ways in, each with two featured items. */
const PathwayCards: React.FC = () => (
  <Cards>
    {PATHWAYS.map((pathway) => (
      <PathwayCard key={pathway.eyebrow} pathway={pathway} />
    ))}
  </Cards>
)

export default PathwayCards
