import React from "react"
import styled from "@emotion/styled"
import { RiArrowRightSLine } from "@remixicon/react"
import { Link } from "../Link/Link"
import { theme } from "../ThemeProvider/ThemeProvider"

const BreadcrumbsContainer = styled.nav({
  display: "inline-flex",
  paddingBottom: "16px",
  alignItems: "flex-start",
  overflow: "hidden",
  width: "100%",
})

const BreadcrumbList = styled.ol({
  display: "flex",
  alignItems: "flex-start",
  overflow: "hidden",
  /** Tripled class outranks `.tiptap.ProseMirror ol`, which would indent the trail inside article and news banners. */
  "&&&": {
    margin: 0,
    padding: 0,
    listStyle: "none",
  },
})

const Breadcrumb = styled.li({
  display: "flex",
  alignItems: "center",
  overflow: "hidden",
})

const BreadcrumbLink = styled(Link)({
  overflow: "hidden",
  textOverflow: "ellipsis",
})

const BreadcrumbText = styled.span({
  textWrap: "nowrap",
  whiteSpace: "nowrap",
  overflow: "hidden",
  textOverflow: "ellipsis",
})

const Separator = styled(RiArrowRightSLine)({
  width: "16px",
  height: "16px",
  margin: "0 4px",
})

const LightSeparator = styled(Separator)({
  color: theme.custom.colors.silverGrayLight,
})

const DarkSeparator = styled(Separator)({
  color: theme.custom.colors.silverGray,
})

const Current = styled(BreadcrumbText)({
  ...theme.typography.body3,
})

const LightCurrent = styled(Current)({
  color: theme.custom.colors.silverGrayDark,
})

const DarkCurrent = styled(Current)({
  color: theme.custom.colors.silverGrayLight,
})

type BreadcrumbsProps = {
  variant: "light" | "dark"
  ancestors: Array<{ href: string; label: string }>
  current?: string | undefined | null
  currentHref?: string | undefined | null
  separatorStyle?: React.CSSProperties
}

const Breadcrumbs: React.FC<BreadcrumbsProps> = (props) => {
  const { variant, ancestors, current, currentHref, separatorStyle } = props
  const linkColor = variant === "light" ? "black" : "white"
  const _Separator = variant === "light" ? LightSeparator : DarkSeparator
  const _Current = variant === "light" ? LightCurrent : DarkCurrent
  return (
    <BreadcrumbsContainer aria-label="Breadcrumb">
      <BreadcrumbList>
        {ancestors.map((ancestor) => (
          <Breadcrumb key={ancestor.label}>
            <BreadcrumbLink
              size="small"
              href={ancestor.href}
              color={linkColor}
              hovercolor={linkColor}
            >
              <BreadcrumbText>{ancestor.label}</BreadcrumbText>
            </BreadcrumbLink>
            <_Separator
              aria-hidden="true"
              data-testid="breadcrumb-separator"
              style={separatorStyle}
            />
          </Breadcrumb>
        ))}
        {current ? (
          <Breadcrumb>
            {currentHref ? (
              <BreadcrumbLink
                size="small"
                href={currentHref}
                color={linkColor}
                hovercolor={linkColor}
                aria-current="page"
              >
                <BreadcrumbText>{current}</BreadcrumbText>
              </BreadcrumbLink>
            ) : (
              <_Current aria-current="page">{current}</_Current>
            )}
          </Breadcrumb>
        ) : null}
      </BreadcrumbList>
    </BreadcrumbsContainer>
  )
}

export { Breadcrumbs }
export type { BreadcrumbsProps }
