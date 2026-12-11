import React from "react"
import styled from "@emotion/styled"
import Skeleton from "@mui/material/Skeleton"
import { RiAwardFill } from "@remixicon/react"
import type { LinkTargetProps } from "../Card/Card"
import type { PushUrl } from "../LinkAdapter/LinkAdapter"
import { ListCardCondensed } from "../Card/ListCardCondensed"
import { ActionButton } from "@mitodl/smoot-design"
import { theme } from "../ThemeProvider/ThemeProvider"

type ActionButtonInfo = {
  onClick: (event: React.MouseEvent<HTMLButtonElement>) => void
  "aria-label": string
  filled?: boolean
  icon: React.ReactNode
}

interface BaseLearningResourceCardProps {
  isLoading?: boolean
  className?: string
  href?: string
  /**
   * If set, a plain click on the card's title link pushes this URL instead of
   * navigating to `href`. A click on the card body reaches it too, via the
   * forwarding in `useClickChildLink`.
   */
  pushUrl?: PushUrl
  /**
   * Called when the title link is clicked, including clicks the card body
   * forwards to it. Not called for clicks on the card's action buttons.
   */
  onLinkClick?: React.MouseEventHandler<HTMLAnchorElement>
  headingLevel?: number
  // Display data
  title?: string
  resourceType?: string
  /**
   * The price to take the course/program. May be "Free" if there is a free
   * enrollment mode. Mutually exclusive with certificatePrice in practice:
   * - free-only → resourcePrice="Free", certificatePrice=null
   * - paid-only → resourcePrice=productPrice, certificatePrice=null
   * - both free and paid → resourcePrice="Free", certificatePrice=productPrice
   * - neither → both null
   */
  resourcePrice?: string | null
  /**
   * The price of the certificate, shown when the course/program can be taken
   * for free but a paid certificate is also available.
   */
  certificatePrice?: string | null
  hasCertificate?: boolean
  certificateTypeName?: string
  startLabel?: string
  startDate?: React.ReactNode
  actions?: ActionButtonInfo[]
  lang?: string
  ariaLabel?: string
  footerContent?: React.ReactNode
  draggable?: boolean
  editMenu?: React.ReactNode | null
}

const CondensedLoading = styled.div`
  padding: 16px;
`

const CardLabel = styled.span`
  color: ${theme.custom.colors.silverGrayDark};
  ${theme.breakpoints.down("sm")} {
    display: none;
  }
`

const CardValue = styled.span(({ theme }) => ({
  color: theme.custom.colors.darkGray2,
}))

const ListCertificate = styled.div`
  border-radius: 4px;
  background-color: ${theme.custom.colors.lightGray1};
  padding: 4px;
  color: ${theme.custom.colors.silverGrayDark};
  gap: 4px;
  margin: 0 16px 0 auto;

  ${{ ...theme.typography.subtitle3 }}

  svg {
    width: 16px;
    height: 16px;
  }

  ${theme.breakpoints.down("md")} {
    ${{ ...theme.typography.body4 }}
    padding: 2px 4px;
    color: ${theme.custom.colors.darkGray2};
    gap: 2px;

    svg {
      width: 12px;
      height: 12px;
      fill: ${theme.custom.colors.silverGrayDark};
    }

    margin: 0 12px 0 auto;
  }

  display: flex;
  align-items: center;
`

const CertificateTypeName = styled.span(({ theme }) => ({
  [theme.breakpoints.down("sm")]: {
    display: "none",
  },
}))

const CertificateGenericLabel = styled.span(({ theme }) => ({
  [theme.breakpoints.up("sm")]: {
    display: "none",
  },
}))

const ListPrice = styled.div`
  ${{ ...theme.typography.subtitle2 }}
  color: ${theme.custom.colors.darkGray2};
  ${theme.breakpoints.down("md")} {
    ${{ ...theme.typography.subtitle3 }}
  }
`

const BorderSeparator = styled.div`
  div {
    display: inline;
  }

  div + div {
    margin-left: 8px;
    padding-left: 8px;
    border-left: 1px solid ${theme.custom.colors.lightGray2};
  }
`

const ListCardActionButton = styled(ActionButton)(({ theme }) => ({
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

const BaseLearningResourceCard: React.FC<BaseLearningResourceCardProps> = ({
  isLoading,
  className,
  href,
  pushUrl,
  onLinkClick,
  headingLevel = 6,
  title,
  resourceType,
  resourcePrice,
  certificatePrice,
  hasCertificate,
  certificateTypeName,
  startLabel,
  startDate,
  actions = [],
  lang,
  ariaLabel,
  footerContent,
  draggable = false,
  editMenu = null,
}) => {
  /**
   * Re-pairs href with pushUrl and onLinkClick, which arrive here as
   * independent optionals but are a discriminated set on the Title components.
   */
  const linkTarget: LinkTargetProps = href
    ? { href, pushUrl, onClick: onLinkClick }
    : {}

  if (isLoading) {
    return (
      <ListCardCondensed className={className}>
        <ListCardCondensed.Content>
          <CondensedLoading>
            <Skeleton variant="text" width="6%" />
            <Skeleton variant="text" width="60%" style={{ marginBottom: 8 }} />
            <Skeleton variant="text" width="20%" />
          </CondensedLoading>
        </ListCardCondensed.Content>
      </ListCardCondensed>
    )
  }

  return (
    <ListCardCondensed
      as="article"
      aria-label={ariaLabel}
      forwardClicksToLink
      className={className}
      draggable={draggable}
    >
      <ListCardCondensed.Info>
        <>
          {resourceType && <span>{resourceType}</span>}
          {hasCertificate && (
            <ListCertificate>
              <RiAwardFill />
              <CertificateGenericLabel>
                Certificate{certificatePrice ? ":" : ""}
              </CertificateGenericLabel>
              <CertificateTypeName>
                {certificateTypeName || "Certificate"}
                {certificatePrice ? ":" : ""}
              </CertificateTypeName>
              {certificatePrice ? " " : ""}
              {certificatePrice}
            </ListCertificate>
          )}
          {resourcePrice && <ListPrice>{resourcePrice}</ListPrice>}
        </>
      </ListCardCondensed.Info>
      {title && (
        <ListCardCondensed.Title
          {...linkTarget}
          lang={lang}
          role="heading"
          aria-level={headingLevel}
        >
          {title}
        </ListCardCondensed.Title>
      )}
      <ListCardCondensed.Actions>
        {actions.map((action, index) => (
          <ListCardActionButton
            key={index}
            edge="circular"
            size="small"
            {...(action.filled
              ? { variant: "primary" as const }
              : {
                  color: "secondary" as const,
                  variant: "secondary" as const,
                })}
            aria-label={action["aria-label"]}
            onClick={action.onClick}
          >
            {action.icon}
          </ListCardActionButton>
        ))}
        {editMenu}
      </ListCardCondensed.Actions>
      <ListCardCondensed.Footer>
        {footerContent ? (
          footerContent
        ) : startDate ? (
          <BorderSeparator>
            <div>
              {startLabel && <CardLabel>{startLabel}</CardLabel>}{" "}
              <CardValue>{startDate}</CardValue>
            </div>
          </BorderSeparator>
        ) : null}
      </ListCardCondensed.Footer>
    </ListCardCondensed>
  )
}

export { BaseLearningResourceCard }
export type { BaseLearningResourceCardProps, ActionButtonInfo }
