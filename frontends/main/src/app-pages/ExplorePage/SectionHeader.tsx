import React from "react"
import Link from "next/link"
import { styled } from "ol-components"
import { RiArrowRightLine } from "@remixicon/react"

const Root = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "flex-end",
  justifyContent: "space-between",
  gap: "24px",
  [theme.breakpoints.down("sm")]: {
    flexDirection: "column",
    alignItems: "flex-start",
    gap: "16px",
  },
}))

const Text = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "12px",
  minWidth: 0,
})

/** The short red rule above every section title. */
const Rule = styled.span(({ theme }) => ({
  display: "block",
  width: "52px",
  height: "2px",
  backgroundColor: theme.custom.colors.red,
}))

const notDark = { shouldForwardProp: (prop: string) => prop !== "dark" }

const Title = styled(
  "h2",
  notDark,
)<{ dark?: boolean }>(({ theme, dark }) => ({
  ...theme.typography.h3,
  color: dark ? theme.custom.colors.white : theme.custom.colors.black,
  margin: 0,
}))

const Subtitle = styled(
  "p",
  notDark,
)<{ dark?: boolean }>(({ theme, dark }) => ({
  ...theme.typography.body1,
  fontSize: theme.typography.pxToRem(18),
  lineHeight: theme.typography.pxToRem(26),
  color: dark ? theme.custom.colors.white : theme.custom.colors.black,
  margin: 0,
}))

/** "Browse videos →". */
export const CtaLink = styled(Link)(({ theme }) => ({
  ...theme.typography.subtitle2,
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  flexShrink: 0,
  color: theme.custom.colors.mitRed,
  textDecoration: "none",
  svg: { width: "18px", height: "18px" },
  "&:hover": { textDecoration: "underline" },
}))

type SectionHeaderProps = {
  /** The title's id, for the section's aria-labelledby. */
  id: string
  title: string
  subtitle?: string
  cta?: { label: string; href: string }
  /** White text, for the dark Read section. */
  dark?: boolean
  className?: string
}

/** A section's red rule, title and subtitle, with an optional link beside. */
const SectionHeader: React.FC<SectionHeaderProps> = ({
  id,
  title,
  subtitle,
  cta,
  dark,
  className,
}) => (
  <Root className={className}>
    <Text>
      <Rule aria-hidden />
      <Title id={id} dark={dark}>
        {title}
      </Title>
      {subtitle && <Subtitle dark={dark}>{subtitle}</Subtitle>}
    </Text>
    {cta && (
      <CtaLink href={cta.href}>
        {cta.label}
        <RiArrowRightLine aria-hidden />
      </CtaLink>
    )}
  </Root>
)

export default SectionHeader
