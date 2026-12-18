import React, { useState } from "react"
import Image from "next/image"
import { Skeleton, styled } from "ol-components"
import { initials } from "ol-utilities"
import { ActionButton } from "@mitodl/smoot-design"
import { RiArrowLeftLine, RiArrowRightLine } from "@remixicon/react"
import { useQuery } from "@tanstack/react-query"
import { testimonialsQueries } from "api/hooks/testimonials"
import type { Attestation } from "api/v0"
import { getSupportShareStoryUrl } from "@/common/config"
import { env } from "@/env"
import { Section, SectionInner, SectionTitle } from "./SectionLayout"
import { FREESIA_STORY_URL } from "./links"
import { FEATURED_TESTIMONIAL_PARAMS } from "./queryParams"
import TextLink from "./TextLink"

/** The design's avatar row fits six beside the arrows. */
export const MAX_TESTIMONIALS = 6

type TestimonialExtras = {
  location: string
  summary: string
  imageAlt: string
  storyLabel: string
  storyUrl: string
}

/**
 * Details the design shows that the Attestation model doesn't have yet,
 * keyed by attestant name so they never appear beside someone else's quote.
 * TODO: move these onto the model and delete this map.
 */
export const TESTIMONIAL_EXTRAS: Record<string, TestimonialExtras> = {
  "Freesia Gaul": {
    location: "Australia",
    summary:
      "Freesia taught herself circuits with free MIT courses, then built a low-cost haptic VR glove that won the People’s Choice award at SXSW Sydney 2025.",
    imageAlt: "Freesia Gaul wearing her haptic VR glove",
    storyLabel: "Read Freesia’s story",
    storyUrl: FREESIA_STORY_URL,
  },
}

/**
 * Locally, media URLs are paths on the API host ("/media/..."); with S3 they
 * are already absolute. Resolve both against the API.
 */
const mediaUrl = (url: string) =>
  new URL(url, env("NEXT_PUBLIC_MITOL_API_BASE_URL")).toString()

const Band = styled(Section)(({ theme }) => ({
  [theme.breakpoints.up("md")]: {
    paddingTop: "64px",
    paddingBottom: "64px",
  },
}))

const Inner = styled(SectionInner)(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "40px",
  [theme.breakpoints.down("sm")]: {
    gap: "24px",
  },
}))

const Header = styled.div(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  color: theme.custom.colors.darkGray2,
}))

const Description = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  fontSize: theme.typography.pxToRem(18),
  lineHeight: theme.typography.pxToRem(26),
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body1Loose,
  },
}))

/**
 * The text column is as tall as the photo: the story is centred in it and the
 * avatars and arrows sit at its bottom, so they stay put as stories change.
 */
const Content = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "stretch",
  gap: "56px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "stretch",
    gap: "32px",
  },
}))

/** 520px wide at the design width: the photo, with the share prompt below it. */
const Left = styled.div(({ theme }) => ({
  flex: "0 1 520px",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  [theme.breakpoints.down("md")]: {
    flex: "none",
  },
}))

const Photo = styled.div(({ theme }) => ({
  position: "relative",
  aspectRatio: "520 / 590",
  borderRadius: "4px",
  overflow: "hidden",
  img: {
    objectFit: "cover",
  },
  [theme.breakpoints.down("md")]: {
    aspectRatio: "4 / 3",
  },
}))

/**
 * At least as tall as the photo at the design width, with or without one, so
 * the avatars and arrows stay put whatever the story.
 */
const Right = styled.div(({ theme }) => ({
  flex: "1 1 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "48px",
  [theme.breakpoints.up("md")]: {
    minHeight: "590px",
  },
}))

const Story = styled.div({
  flex: "1 0 auto",
  display: "flex",
  flexDirection: "column",
  justifyContent: "center",
  gap: "24px",
})

const QuoteBlock = styled.figure({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
  margin: 0,
})

const Quote = styled.blockquote(({ theme }) => ({
  ...theme.typography.h3,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h5,
    fontSize: theme.typography.pxToRem(20),
    lineHeight: theme.typography.pxToRem(28),
  },
}))

const Attribution = styled.figcaption(({ theme }) => ({
  ...theme.typography.subtitle1,
  lineHeight: theme.typography.pxToRem(26),
  color: theme.custom.colors.darkGray2,
}))

const Summary = styled.p(({ theme }) => ({
  ...theme.typography.body1Loose,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.body2Loose,
  },
}))

const Prompt = styled.p(({ theme }) => ({
  ...theme.typography.body1Loose,
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  columnGap: "12px",
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const Picker = styled.div({
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: "16px",
})

/**
 * 64px portraits; the selected one is ringed in red with 12px of space
 * inside the ring, the rest have 8px, so they stay centred in the row.
 */
const AvatarButton = styled.button(({ theme }) => ({
  display: "flex",
  padding: "8px",
  border: "none",
  borderRadius: "50%",
  background: "none",
  cursor: "pointer",
  "&[aria-pressed='true']": {
    padding: "10px",
    border: `2px solid ${theme.custom.colors.red}`,
    cursor: "default",
  },
  "&:focus-visible": {
    outline: `2px solid ${theme.custom.colors.darkGray2}`,
    outlineOffset: "2px",
  },
  [theme.breakpoints.down("sm")]: {
    padding: "4px",
    "&[aria-pressed='true']": {
      padding: "6px",
    },
  },
}))

const Avatar = styled.span(({ theme }) => ({
  ...theme.typography.h5,
  position: "relative",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "64px",
  height: "64px",
  borderRadius: "50%",
  overflow: "hidden",
  backgroundColor: theme.custom.colors.lightGray2,
  color: theme.custom.colors.darkGray2,
  img: {
    objectFit: "cover",
  },
  [theme.breakpoints.down("sm")]: {
    width: "48px",
    height: "48px",
  },
}))

const Arrows = styled.div({
  display: "flex",
  gap: "12px",
  padding: "8px",
})

/**
 * Gray, as in the design; it wraps around, so it is never disabled. The
 * design's Silver Gray is 2.77:1 on the section's background, below the 3:1
 * WCAG asks of icons, so this uses the darker shade.
 */
const PreviousButton = styled(ActionButton)(({ theme }) => ({
  color: theme.custom.colors.silverGrayDark,
}))

/** Roughly the loaded content's height, so the page doesn't jump. */
const ContentSkeleton = styled(Skeleton)(({ theme }) => ({
  height: "640px",
  [theme.breakpoints.down("sm")]: {
    height: "800px",
  },
}))

const newTab = { target: "_blank", rel: "noopener noreferrer" }

const TestimonialAvatar: React.FC<{ attestation: Attestation }> = ({
  attestation,
}) => {
  const src = attestation.avatar_medium ?? attestation.avatar
  // A portrait that fails to load shows the initials, as a missing one does.
  const [failed, setFailed] = useState(false)
  return (
    <Avatar>
      {src && !failed ? (
        <Image
          src={mediaUrl(src)}
          alt=""
          fill
          sizes="64px"
          onError={() => setFailed(true)}
        />
      ) : (
        initials(attestation.attestant_name)
      )}
    </Avatar>
  )
}

const TestimonialContent: React.FC<{
  attestations: Attestation[]
  shareStoryUrl?: string
}> = ({ attestations, shareStoryUrl }) => {
  const [selectedIndex, setSelected] = useState(0)
  const count = attestations.length
  // A refetch can return fewer stories than the visitor's selection; fall back
  // to the first.
  const inRange = (i: number) => (i < count ? i : 0)
  const selected = inRange(selectedIndex)
  const attestation = attestations[selected]
  const extras = TESTIMONIAL_EXTRAS[attestation.attestant_name]
  const step = (by: number) =>
    setSelected((i) => (inRange(i) + by + count) % count)

  const sharePrompt = shareStoryUrl ? (
    <Prompt>
      Has MIT helped you learn?
      <TextLink href={shareStoryUrl} {...newTab}>
        Share your story
        <RiArrowRightLine aria-hidden />
      </TextLink>
    </Prompt>
  ) : null

  return (
    <Content>
      {/* Without a cover, the story takes the whole width and the share
          prompt follows it. */}
      {attestation.cover ? (
        <Left>
          <Photo>
            <Image
              src={mediaUrl(attestation.cover)}
              alt={extras?.imageAlt ?? ""}
              fill
              sizes="(max-width: 900px) 100vw, 520px"
            />
          </Photo>
          {sharePrompt}
        </Left>
      ) : null}
      <Right>
        <Story aria-live="polite">
          <QuoteBlock>
            <Quote>“{attestation.quote}”</Quote>
            <Attribution>
              {attestation.attestant_name}
              {extras ? ` · ${extras.location}` : null}
            </Attribution>
          </QuoteBlock>
          {extras ? (
            <>
              <Summary>{extras.summary}</Summary>
              <div>
                <TextLink href={extras.storyUrl} {...newTab}>
                  {extras.storyLabel}
                  <RiArrowRightLine aria-hidden />
                </TextLink>
              </div>
            </>
          ) : null}
        </Story>
        {count > 1 ? (
          <Picker role="group" aria-label="More stories">
            {attestations.map((item, i) => (
              <AvatarButton
                key={item.id}
                type="button"
                aria-pressed={i === selected}
                aria-label={`Show ${item.attestant_name}’s story`}
                onClick={() => setSelected(i)}
              >
                <TestimonialAvatar attestation={item} />
              </AvatarButton>
            ))}
            <Arrows>
              <PreviousButton
                variant="text"
                size="medium"
                aria-label="Show previous story"
                onClick={() => step(-1)}
              >
                <RiArrowLeftLine aria-hidden />
              </PreviousButton>
              <ActionButton
                variant="primary"
                size="medium"
                aria-label="Show next story"
                onClick={() => step(1)}
              >
                <RiArrowRightLine aria-hidden />
              </ActionButton>
            </Arrows>
          </Picker>
        ) : null}
        {attestation.cover ? null : sharePrompt}
      </Right>
    </Content>
  )
}

const TestimonialSection: React.FC = () => {
  const shareStoryUrl = getSupportShareStoryUrl()
  // The route prefetches this on the server, so the page normally renders
  // with the testimonials (or without the section) and the placeholder below
  // only shows if that prefetch failed.
  const { data, isLoading } = useQuery(
    testimonialsQueries.list(FEATURED_TESTIMONIAL_PARAMS),
  )
  const attestations = data?.results.slice(0, MAX_TESTIMONIALS) ?? []

  // Nothing to feature: leave the section out rather than show an empty card.
  if (!isLoading && attestations.length === 0) return null

  return (
    <Band shade="gray">
      <Inner>
        <Header>
          <SectionTitle>The impact of open education</SectionTitle>
          <Description>
            See how access to MIT learning experiences is making a difference in
            people's lives and careers.
          </Description>
        </Header>
        {attestations.length ? (
          <TestimonialContent
            attestations={attestations}
            shareStoryUrl={shareStoryUrl}
          />
        ) : (
          <ContentSkeleton
            variant="rectangular"
            aria-busy="true"
            data-testid="testimonial-skeleton"
          />
        )}
      </Inner>
    </Band>
  )
}

export default TestimonialSection
