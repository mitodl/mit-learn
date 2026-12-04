import React from "react"
import Link from "next/link"
import { styled } from "ol-components"
import { RiArrowRightLine } from "@remixicon/react"

const StyledLink = styled(Link, {
  shouldForwardProp: (prop) => prop !== "$light",
})<{ $light?: boolean }>(({ theme, $light }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "8px",
  ...theme.typography.subtitle2,
  color: $light ? theme.custom.colors.white : theme.custom.colors.mitRed,
  textDecoration: "none",
  svg: {
    width: "18px",
    height: "18px",
    flexShrink: 0,
  },
  "&:hover": {
    textDecoration: "underline",
  },
}))

type CtaLinkProps = {
  href: string
  children: React.ReactNode
  /** White, for dark backgrounds. */
  light?: boolean
  className?: string
}

/** A red (or white) text link with a trailing arrow. */
const CtaLink: React.FC<CtaLinkProps> = ({
  href,
  children,
  light,
  className,
}) => (
  <StyledLink href={href} $light={light} className={className}>
    {children}
    <RiArrowRightLine aria-hidden />
  </StyledLink>
)

export default CtaLink
