import React from "react"
import { Typography, styled, Container } from "ol-components"
import { ButtonLink } from "@mitodl/smoot-design"
import { backgroundSrcSetCSS } from "ol-utilities"
import { useUserMe } from "api/hooks/user"
import * as urls from "@/common/urls"
import personalizeImage from "@/public/images/homepage/personalize-image.png"
import personalizeBgImage from "@/public/images/homepage/personalize-bg.png"

const FullWidthBackground = styled.div(({ theme }) => ({
  padding: "80px 0",
  background: `${backgroundSrcSetCSS(personalizeBgImage)} center top no-repeat`,
  backgroundSize: "cover",
  [theme.breakpoints.down("md")]: {
    padding: "40px 0",
  },
}))

const PersonalizeContainer = styled(Container)(({ theme }) => ({
  display: "flex",
  justifyContent: "center",
  alignItems: "center",
  gap: "80px",
  [theme.breakpoints.down("md")]: {
    gap: "40px",
  },
  [theme.breakpoints.down("sm")]: {
    gap: "28px",
    flexDirection: "column",
  },
}))

const ImageContainer = styled.img(({ theme }) => ({
  display: "flex",
  alignItems: "end",
  minWidth: "0px",
  maxWidth: "646px",
  [theme.breakpoints.up("sm")]: {
    /**
     * Flex 1, combined with the maxWidth, was causing the image to be stretched
     * on Safari. We don't need flex 1 on the mobile layout, so omit it there.
     */
    flex: 1,
  },
  [theme.breakpoints.down("sm")]: {
    maxWidth: "100%",
  },
}))

const ControlsContainer = styled.section(({ theme }) => ({
  maxWidth: "442px",
  flex: 1,
  color: theme.custom.colors.white,
  display: "flex",
  alignItems: "start",
  flexDirection: "column",
  gap: "32px",
}))
const TextContainer = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "20px",
})

const AUTH_TEXT_DATA = {
  authenticated: {
    title: "Continue Your Journey",
    text: "Ready to keep learning? Choose from your saved courses, find personalized recommendations, and see what's trending on your dashboard.",
    linkProps: {
      children: "My Dashboard",
      href: urls.DASHBOARD_HOME,
    },
  },
  anonymous: {
    title: "Personalize Your Journey",
    text: "As a member, get personalized recommendations, curate learning lists, and follow your areas of interest.",
    linkProps: {
      children: "Sign Up for Free",
      href: urls.auth({
        next: { pathname: urls.DASHBOARD_HOME, searchParams: null },
      }),
    },
  },
}

/** The redesigned home page's copy for signed-out visitors. */
const REDESIGN_ANONYMOUS_TEXT =
  "Find courses that match your interests and goals, get personalized recommendations, and save courses for later. Fill out a free profile to get started."

const PersonalizeContent: React.FC<PersonalizeSectionProps> = ({
  redesign,
}) => {
  const { data: user, isLoading } = useUserMe()

  if (isLoading) {
    return <ControlsContainer />
  }
  const authenticated = user?.is_authenticated
  const key = authenticated ? "authenticated" : "anonymous"
  const { title, linkProps } = AUTH_TEXT_DATA[key]
  const text =
    redesign && !authenticated
      ? REDESIGN_ANONYMOUS_TEXT
      : AUTH_TEXT_DATA[key].text
  return (
    <ControlsContainer>
      <TextContainer>
        <Typography component="h2" typography={{ xs: "h3", md: "h2" }}>
          {title}
        </Typography>
        <Typography typography={{ xs: "body2", md: "body1" }}>
          {text}
        </Typography>
      </TextContainer>
      <ButtonLink size="large" responsive {...linkProps}>
        {linkProps.children}
      </ButtonLink>
    </ControlsContainer>
  )
}

type PersonalizeSectionProps = {
  /** The redesigned home page's copy. */
  redesign?: boolean
}

const PersonalizeSection: React.FC<PersonalizeSectionProps> = ({
  redesign,
}) => {
  return (
    <FullWidthBackground>
      <PersonalizeContainer>
        <ImageContainer src={personalizeImage.src} alt="" />
        <PersonalizeContent redesign={redesign} />
      </PersonalizeContainer>
    </FullWidthBackground>
  )
}

export default PersonalizeSection
