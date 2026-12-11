import React, { ReactNode } from "react"
import type { AriaRole, AriaAttributes } from "react"
import styled from "@emotion/styled"
import { theme } from "../ThemeProvider/ThemeProvider"
import { Linkable } from "./Card"
import type { LinkTargetProps } from "./Card"
import { TruncateText } from "../TruncateText/TruncateText"
import { ActionButton } from "@mitodl/smoot-design"

export const Body = styled.div`
  flex-grow: 1;
  margin: 24px;
  ${theme.breakpoints.down("md")} {
    margin: 12px;
    min-width: 190px;
  }

  display: flex;
  flex-direction: column;
  justify-content: space-between;
`

export const DragArea = styled.div`
  margin: 16px -6px 16px 16px;
  padding-right: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-right: 1px solid ${theme.custom.colors.lightGray2};

  ${theme.breakpoints.down("md")} {
    margin: 12px 0 12px 12px;
    padding-right: 4px;
  }

  svg {
    fill: ${theme.custom.colors.silverGrayDark};
    width: 24px;
    height: 24px;
    ${theme.breakpoints.down("md")} {
      width: 20px;
      height: 20px;
    }
  }
`

export const Info = styled.div`
  ${{ ...theme.typography.subtitle3 }}
  margin-bottom: 16px;
  ${theme.breakpoints.down("md")} {
    ${{ ...theme.typography.subtitle4 }}
    margin-bottom: 8px;
  }

  color: ${theme.custom.colors.silverGrayDark};
  display: flex;
  justify-content: space-between;
  align-items: center;
`

export type TitleProps = {
  children?: ReactNode
  lang?: string
  role?: AriaRole
} & AriaAttributes &
  LinkTargetProps

export const Title: React.FC<TitleProps> = styled(Linkable)`
  flex-grow: 1;
  color: ${theme.custom.colors.darkGray2};
  text-overflow: ellipsis;
  ${{ ...theme.typography.subtitle1 }}
  height: ${theme.typography.pxToRem(40)};
  margin: 0;
  ${theme.breakpoints.down("md")} {
    ${{ ...theme.typography.subtitle3 }}
    height: ${theme.typography.pxToRem(32)};
  }
`

export const LinkableTitle = ({
  title,
  lineClamp = 2,
}: {
  title: TitleProps
  lineClamp?: number
}) => {
  const { role, "aria-level": ariaLevel, lang, children, ...rest } = title

  return (
    <Title data-card-link={!!title.href} {...rest}>
      <span role={role} aria-level={ariaLevel}>
        <TruncateText lineClamp={lineClamp} lang={lang}>
          {children}
        </TruncateText>
      </span>
    </Title>
  )
}

export const Footer = styled.span`
  display: block;
  ${{ ...theme.typography.body3 }}
  color: ${theme.custom.colors.darkGray2};
  white-space: nowrap;
`

export const ListCardActionButton = styled(ActionButton)<{
  isMobile?: boolean
}>(({ theme }) => ({
  [theme.breakpoints.down("md")]: {
    borderStyle: "none",
    width: "24px",
    height: "24px",
    svg: {
      width: "16px",
      height: "16px",
    },
  },
}))
