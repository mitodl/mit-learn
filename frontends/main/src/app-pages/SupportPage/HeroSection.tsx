import React from "react"
import { Breadcrumbs, styled } from "ol-components"
import { ButtonLink } from "@mitodl/smoot-design"
import type { RemixiconComponentType } from "@remixicon/react"
import { RiArrowRightLine, RiHeartLine, RiTeamLine } from "@remixicon/react"
import { getSupportShareStoryUrl } from "@/common/config"
import { HOME } from "@/common/urls"
import { Section, SectionInner } from "./SectionLayout"
import { OPEN_LEARNING_GIVE_URL } from "./links"

const HeroBand = styled(Section)(({ theme }) => ({
  position: "relative",
  overflow: "hidden",
  padding: "80px 24px",
  backgroundImage: `linear-gradient(114deg, ${theme.custom.colors.lightGray2} 0%, ${theme.custom.colors.white} 100%)`,
  borderBottom: `1px solid ${theme.custom.colors.lightGray2}`,
  [theme.breakpoints.down("md")]: {
    padding: "40px 16px 56px",
  },
  [theme.breakpoints.down("sm")]: {
    padding: "32px 16px",
  },
}))

/**
 * The design's backdrop of fine vertical lines: a 1527×3164 drawing turned a
 * quarter, so it lies 3164 wide and 1527 tall. It is placed relative to the
 * centre of the band, as the content is, so the lines sit in the same place
 * behind it at any width.
 */
const Lines = styled.div({
  position: "absolute",
  top: "-454px",
  left: "calc(50% - 1743px)",
  width: "3164px",
  height: "1527px",
  pointerEvents: "none",
  img: {
    position: "absolute",
    top: "50%",
    left: "50%",
    width: "1527px",
    height: "3164px",
    transform: "translate(-50%, -50%) rotate(-90deg)",
  },
})

const Inner = styled(SectionInner)(({ theme }) => ({
  position: "relative",
  display: "flex",
  alignItems: "center",
  gap: "72px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "stretch",
    gap: "32px",
  },
  [theme.breakpoints.down("sm")]: {
    gap: "24px",
  },
}))

/** Breadcrumbs carry 16px of bottom padding; 24px more makes the design's 40px. */
const Left = styled.div(({ theme }) => ({
  flex: "0 1 458px",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  [theme.breakpoints.down("md")]: {
    flex: "none",
  },
  [theme.breakpoints.down("sm")]: {
    gap: "8px",
  },
}))

const Copy = styled.div(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
  color: theme.custom.colors.black,
  [theme.breakpoints.down("sm")]: {
    gap: "8px",
  },
}))

const Title = styled.h1(({ theme }) => ({
  ...theme.typography.h1,
  margin: 0,
  [theme.breakpoints.down("md")]: {
    ...theme.typography.h2,
  },
}))

const Subtitle = styled.div(({ theme }) => ({
  ...theme.typography.subtitle1,
  lineHeight: 1.5,
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  p: {
    margin: 0,
  },
  [theme.breakpoints.down("sm")]: {
    gap: "12px",
  },
}))

const Options = styled.ul({
  flex: "1 1 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "40px",
  listStyle: "none",
  margin: 0,
  padding: 0,
})

const Option = styled("li", {
  shouldForwardProp: (prop) => prop !== "highlighted",
})<{ highlighted?: boolean }>(({ theme, highlighted }) => ({
  display: "flex",
  alignItems: "flex-start",
  gap: "24px",
  padding: "24px",
  backgroundColor: theme.custom.colors.white,
  borderBottom: `2px solid ${
    highlighted ? theme.custom.colors.red : theme.custom.colors.darkGray1
  }`,
  borderRadius: "8px",
  filter: "drop-shadow(0 8px 12px rgba(155, 161, 166, 0.24))",
  [theme.breakpoints.down("sm")]: {
    display: "grid",
    gridTemplateColumns: "48px minmax(0, 1fr)",
    alignItems: "start",
    rowGap: "16px",
    columnGap: 0,
    padding: "16px",
  },
}))

const OptionIcon = styled("span", {
  shouldForwardProp: (prop) => prop !== "iconColor",
})<{ iconColor: "red" | "darkGray2" }>(({ theme, iconColor }) => ({
  display: "flex",
  flexShrink: 0,
  color: theme.custom.colors[iconColor],
  svg: {
    width: "40px",
    height: "40px",
  },
  [theme.breakpoints.down("sm")]: {
    svg: {
      width: "32px",
      height: "32px",
    },
  },
}))

const OptionText = styled.div(({ theme }) => ({
  flex: 1,
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "4px",
  color: theme.custom.colors.darkGray2,
}))

const OptionTitle = styled.h2(({ theme }) => ({
  ...theme.typography.h4,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h5,
    fontSize: theme.typography.pxToRem(20),
    lineHeight: theme.typography.pxToRem(28),
  },
}))

const OptionBody = styled.p(({ theme }) => ({
  ...theme.typography.body2Loose,
  margin: 0,
}))

/** Vertically centred beside the text, as in the design. */
const OptionButton = styled(ButtonLink)(({ theme }) => ({
  flexShrink: 0,
  alignSelf: "center",
  width: "174px",
  [theme.breakpoints.down("sm")]: {
    gridColumn: "1 / -1",
    width: "100%",
  },
}))

type SupportOption = {
  title: string
  body: string
  icon: RemixiconComponentType
  iconColor: "red" | "darkGray2"
  cta: string
  href: string
  highlighted?: boolean
  newTab?: boolean
}

const HeroSection: React.FC = () => {
  const shareStoryUrl = getSupportShareStoryUrl()
  const options: SupportOption[] = [
    {
      title: "Give",
      body: "Support the continued availability of free and open MIT education.",
      icon: RiHeartLine,
      iconColor: "red",
      cta: "Make a gift",
      href: OPEN_LEARNING_GIVE_URL,
      highlighted: true,
    },
  ]
  if (shareStoryUrl) {
    options.push({
      title: "Share your story",
      body: "Tell us how open learning has made a difference for you.",
      icon: RiTeamLine,
      iconColor: "darkGray2",
      cta: "Share your story",
      href: shareStoryUrl,
      newTab: true,
    })
  }

  return (
    <HeroBand>
      <Lines aria-hidden>
        {/* eslint-disable-next-line @next/next/no-img-element -- a fixed-size decorative SVG; next/image adds nothing. */}
        <img src="/images/support/hero-lines.svg" alt="" />
      </Lines>
      <Inner>
        <Left>
          <Breadcrumbs
            variant="light"
            ancestors={[{ href: HOME, label: "Home" }]}
            current="Support"
          />
          <Copy>
            <Title>Support open education.</Title>
            <Subtitle>
              <p>
                Help keep MIT’s high-quality educational resources available to
                learners everywhere.
              </p>
              <p>Your support can take many forms.</p>
            </Subtitle>
          </Copy>
        </Left>
        <Options>
          {options.map(({ icon: Icon, ...option }) => (
            <Option key={option.title} highlighted={option.highlighted}>
              <OptionIcon aria-hidden iconColor={option.iconColor}>
                <Icon />
              </OptionIcon>
              <OptionText>
                <OptionTitle>{option.title}</OptionTitle>
                <OptionBody>{option.body}</OptionBody>
              </OptionText>
              <OptionButton
                variant={option.highlighted ? "primary" : "secondary"}
                size="medium"
                href={option.href}
                endIcon={<RiArrowRightLine aria-hidden />}
                {...(option.newTab
                  ? { target: "_blank", rel: "noopener noreferrer" }
                  : {})}
              >
                {option.cta}
              </OptionButton>
            </Option>
          ))}
        </Options>
      </Inner>
    </HeroBand>
  )
}

export default HeroSection
