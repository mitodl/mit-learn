"use client"

import React, { useState } from "react"
import Image from "next/image"
import Link from "next/link"
import { useRouter } from "next-nprogress-bar"
import { Container, styled } from "ol-components"
import {
  RiArrowRightLine,
  RiAwardLine,
  RiFileAddLine,
  RiSearch2Line,
  RiThumbUpLine,
  RiTimeLine,
  RiVerifiedBadgeLine,
} from "@remixicon/react"
import {
  SEARCH,
  SEARCH_CERTIFICATE,
  SEARCH_FREE,
  SEARCH_NEW,
  SEARCH_POPULAR,
  SEARCH_UPCOMING,
  TOPICS,
  querifiedSearchUrl,
} from "@/common/urls"
import { analytics } from "@/common/analytics"
import PathwayCards from "./PathwayCards"
import UniversalLearning from "./UniversalLearning"
import { PLACEHOLDER_HREF } from "./links"

/**
 * Light gray, with a faded photo of the Great Dome in the top left corner
 * that the gradients dissolve into the gray.
 */
const Banner = styled.section(({ theme }) => ({
  position: "relative",
  overflow: "hidden",
  backgroundColor: theme.custom.colors.lightGray1,
  paddingBottom: "80px",
  [theme.breakpoints.down("md")]: {
    paddingBottom: "48px",
  },
}))

const BackgroundPhoto = styled.div({
  position: "absolute",
  top: 0,
  left: 0,
  width: "68%",
  height: "54%",
  opacity: 0.2,
  pointerEvents: "none",
})

const BackgroundFade = styled.div({
  position: "absolute",
  inset: 0,
  pointerEvents: "none",
  backgroundImage: [
    "linear-gradient(180deg, rgba(243, 244, 248, 0) 27.8%, rgb(243, 244, 248) 51.7%)",
    "linear-gradient(270deg, rgb(243, 244, 248) 38.5%, rgba(243, 244, 248, 0) 63.8%)",
  ].join(", "),
})

const Content = styled(Container)({
  position: "relative",
})

/** The title on the left, the search on the right. */
const Top = styled.div(({ theme }) => ({
  display: "flex",
  gap: "24px",
  alignItems: "center",
  paddingTop: "88px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "stretch",
    gap: "32px",
    paddingTop: "48px",
  },
  [theme.breakpoints.down("sm")]: {
    paddingTop: "32px",
  },
}))

const TitleBlock = styled.div(({ theme }) => ({
  flexShrink: 0,
  width: "496px",
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  [theme.breakpoints.down("lg")]: {
    width: "400px",
  },
  [theme.breakpoints.down("md")]: {
    width: "auto",
  },
}))

const Rule = styled.span(({ theme }) => ({
  display: "block",
  width: "48px",
  height: "2px",
  backgroundColor: theme.custom.colors.red,
}))

const Institute = styled.p(({ theme }) => ({
  ...theme.typography.subtitle2,
  color: theme.custom.colors.mitRed,
  margin: 0,
}))

const Title = styled.h1(({ theme }) => ({
  fontFamily: theme.typography.fontFamily,
  fontWeight: theme.typography.fontWeightBold,
  fontSize: theme.typography.pxToRem(88),
  lineHeight: theme.typography.pxToRem(84),
  letterSpacing: "-2.64px",
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("lg")]: {
    fontSize: theme.typography.pxToRem(72),
    lineHeight: theme.typography.pxToRem(70),
    letterSpacing: "-2px",
  },
  [theme.breakpoints.down("sm")]: {
    fontSize: theme.typography.pxToRem(52),
    lineHeight: theme.typography.pxToRem(52),
    letterSpacing: "-1.5px",
  },
}))

const SearchBlock = styled.div({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

const Lead = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  fontSize: theme.typography.pxToRem(18),
  lineHeight: theme.typography.pxToRem(26),
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const SearchForm = styled.form(({ theme }) => ({
  display: "flex",
  alignItems: "stretch",
  backgroundColor: theme.custom.colors.white,
  border: `2px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "4px",
  "&:focus-within": {
    borderColor: theme.custom.colors.silverGrayLight,
  },
}))

/** The search icon and the input. */
const SearchField = styled.div(({ theme }) => ({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  alignItems: "center",
  gap: "10px",
  padding: "16px 24px",
  color: theme.custom.colors.silverGrayDark,
  svg: { width: "28px", height: "28px", flexShrink: 0 },
  [theme.breakpoints.down("sm")]: {
    padding: "12px 16px",
    svg: { width: "24px", height: "24px" },
  },
}))

const SearchInput = styled.input(({ theme }) => ({
  flex: "1 0 0",
  minWidth: 0,
  border: "none",
  outline: "none",
  background: "transparent",
  ...theme.typography.body1,
  color: theme.custom.colors.darkGray2,
  "&::placeholder": {
    color: theme.custom.colors.silverGrayDark,
    opacity: 1,
  },
}))

const SearchButton = styled.button(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  padding: "16px",
  margin: "-2px -2px -2px 0",
  border: "none",
  borderRadius: "0 4px 4px 0",
  backgroundColor: theme.custom.colors.mitRed,
  color: theme.custom.colors.white,
  cursor: "pointer",
  svg: { width: "28px", height: "28px" },
  "&:hover": {
    backgroundColor: theme.custom.colors.red,
  },
  [theme.breakpoints.down("sm")]: {
    padding: "12px",
    svg: { width: "24px", height: "24px" },
  },
}))

/** "Browse by Topic or AskTIM". */
const Links = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  flexWrap: "wrap",
  gap: "24px",
  ...theme.typography.body2,
  color: theme.custom.colors.silverGrayDark,
  p: { margin: 0 },
}))

const Or = styled.p(({ theme }) => ({
  ...theme.typography.subtitle2,
}))

const TopicLink = styled(Link)(({ theme }) => ({
  color: theme.custom.colors.red,
  textDecoration: "underline",
}))

const AskTimLink = styled(Link)(({ theme }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  padding: "4px 0",
  color: theme.custom.colors.darkGray2,
  textDecoration: "none",
  fontFamily: theme.typography.fontFamily,
  fontSize: theme.typography.pxToRem(16),
  lineHeight: theme.typography.pxToRem(18),
  strong: { fontWeight: theme.typography.fontWeightBold },
  "&:hover": { color: theme.custom.colors.red },
}))

const Pills = styled.ul({
  listStyle: "none",
  margin: 0,
  padding: 0,
  display: "flex",
  flexWrap: "wrap",
  gap: "12px",
})

const Pill = styled(Link, {
  shouldForwardProp: (prop) => prop !== "$dark",
})<{ $dark?: boolean }>(({ theme, $dark }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "4px",
  padding: "8px 16px",
  borderRadius: "100px",
  border: `1px solid ${$dark ? theme.custom.colors.darkGray2 : theme.custom.colors.lightGray2}`,
  backgroundColor: $dark
    ? theme.custom.colors.darkGray2
    : theme.custom.colors.white,
  color: $dark ? theme.custom.colors.white : theme.custom.colors.silverGrayDark,
  ...theme.typography.subtitle3,
  textDecoration: "none",
  whiteSpace: "nowrap",
  transition: "background-color 0.2s, border-color 0.2s",
  svg: { width: "16px", height: "16px", flexShrink: 0 },
  "&:hover": $dark
    ? { backgroundColor: theme.custom.colors.darkGray1 }
    : {
        backgroundColor: theme.custom.colors.lightGray1,
        borderColor: theme.custom.colors.silverGrayLight,
        color: theme.custom.colors.darkGray1,
      },
}))

const PILLS = [
  { label: "Recently Added", href: SEARCH_NEW, Icon: RiFileAddLine },
  { label: "Popular", href: SEARCH_POPULAR, Icon: RiThumbUpLine },
  { label: "Upcoming", href: SEARCH_UPCOMING, Icon: RiTimeLine },
  { label: "Free", href: SEARCH_FREE, Icon: RiVerifiedBadgeLine },
  { label: "With Certificate", href: SEARCH_CERTIFICATE, Icon: RiAwardLine },
  { label: "Explore All", href: SEARCH, Icon: RiSearch2Line, dark: true },
]

const HeroSearchForm: React.FC = () => {
  const [text, setText] = useState("")
  const router = useRouter()
  const onSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const query = text.trim()
    analytics.siteSearched({ query })
    router.push(query ? querifiedSearchUrl({ q: query }) : SEARCH)
  }
  return (
    <SearchForm role="search" onSubmit={onSubmit}>
      <SearchField>
        <RiSearch2Line aria-hidden />
        <SearchInput
          type="search"
          aria-label="Search for"
          placeholder="What do you want to learn?"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </SearchField>
      <SearchButton type="submit" aria-label="Search">
        <RiArrowRightLine aria-hidden />
      </SearchButton>
    </SearchForm>
  )
}

/**
 * The top of the redesigned home page: the title and search, the Explore,
 * Learn and Earn cards, and Universal Learning.
 */
const HeroBanner: React.FC = () => (
  <Banner>
    <BackgroundPhoto aria-hidden>
      <Image
        src="/images/home-redesign/hero-background.jpg"
        alt=""
        fill
        sizes="68vw"
        style={{ objectFit: "cover", objectPosition: "top left" }}
        priority
      />
    </BackgroundPhoto>
    <BackgroundFade aria-hidden />
    <Content>
      <Top>
        <TitleBlock>
          <Rule aria-hidden />
          <Institute>Massachusetts Institute of Technology</Institute>
          <Title>
            Learn
            <br />
            with MIT
          </Title>
        </TitleBlock>
        <SearchBlock>
          <Lead>
            Explore ideas, study free courses, and earn credentials from MIT.
          </Lead>
          <HeroSearchForm />
          <Links>
            <p>
              Browse by{" "}
              <TopicLink
                href={TOPICS}
                onClick={() => analytics.heroBrowseTopicsClicked()}
              >
                Topic
              </TopicLink>
            </p>
            <Or>or</Or>
            <AskTimLink href={PLACEHOLDER_HREF}>
              <Image
                src="/images/home-redesign/ask-tim.svg"
                alt=""
                width={24}
                height={23}
              />
              <span>
                Ask<strong>TIM</strong>
              </span>
            </AskTimLink>
          </Links>
          <Pills>
            {PILLS.map(({ label, href, Icon, dark }) => (
              <li key={label}>
                <Pill href={href} $dark={dark}>
                  <Icon aria-hidden />
                  {label}
                </Pill>
              </li>
            ))}
          </Pills>
        </SearchBlock>
      </Top>
      <PathwayCards />
      <UniversalLearning />
    </Content>
  </Banner>
)

export default HeroBanner
