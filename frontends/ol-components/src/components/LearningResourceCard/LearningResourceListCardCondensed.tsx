import React from "react"
import styled from "@emotion/styled"
import Skeleton from "@mui/material/Skeleton"
import {
  RiAwardFill,
  RiMenuAddLine,
  RiBookmarkLine,
  RiBookmarkFill,
} from "@remixicon/react"
import { ResourceTypeEnum, LearningResource } from "api"
import {
  getLearningResourcePrices,
  getResourceLanguage,
  getBestResourceStartDate,
  showStartAnytime,
  LocalDate,
  pluralize,
} from "ol-utilities"
import { theme } from "../ThemeProvider/ThemeProvider"
import type { PushUrl } from "../LinkAdapter/LinkAdapter"
import type { LinkTargetProps } from "../Card/Card"
import { ListCardCondensed } from "../Card/ListCardCondensed"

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

const actionVariant = (filled?: boolean) =>
  filled
    ? ({ variant: "primary" } as const)
    : ({ color: "secondary", variant: "secondary" } as const)

type ResourceIdCallback = (
  event: React.MouseEvent<HTMLButtonElement>,
  resourceId: number,
) => void

const Count = ({ resource }: { resource: LearningResource }) => {
  if (resource.resource_type !== ResourceTypeEnum.LearningPath) {
    return null
  }
  const count = resource.learning_path?.item_count
  if (count === undefined) {
    return null
  }
  return (
    <div>
      <span>{count}</span> {pluralize("item", count)}
    </div>
  )
}

const StartDate: React.FC<{ resource: LearningResource }> = ({ resource }) => {
  const anytime = showStartAnytime(resource)
  const startDate = getBestResourceStartDate(resource)
  const formatted = anytime
    ? "Anytime"
    : startDate && <LocalDate date={startDate} format="MMMM DD, YYYY" />
  if (!formatted) return null

  return (
    <div>
      <CardLabel>Starts:</CardLabel> <CardValue>{formatted}</CardValue>
    </div>
  )
}

const Format = ({ resource }: { resource: LearningResource }) => {
  const format = resource.delivery?.[0]?.name
  if (!format) return null
  return (
    <div>
      <CardLabel>Format:</CardLabel> <CardValue>{format}</CardValue>
    </div>
  )
}

type LearningResourceListCardCondensedProps = {
  isLoading?: boolean
  resource?: LearningResource | null
  className?: string
  href?: string
  /**
   * If set, a plain click pushes this URL with window.history.pushState
   * rather than navigating to href. See LinkAdapter for the full rules.
   */
  pushUrl?: PushUrl
  /**
   * Called when the title link is clicked, including clicks the card body
   * forwards to it. Not called for clicks on the card's action buttons.
   */
  onLinkClick?: React.MouseEventHandler<HTMLAnchorElement>
  onAddToLearningPathClick?: ResourceIdCallback | null
  onAddToUserListClick?: ResourceIdCallback | null
  editMenu?: React.ReactNode | null
  inUserList?: boolean
  inLearningPath?: boolean
  headingLevel?: number
  draggable?: boolean
}

const LearningResourceListCardCondensed: React.FC<
  LearningResourceListCardCondensedProps
> = ({
  isLoading,
  resource,
  className,
  href,
  pushUrl,
  onLinkClick,
  onAddToLearningPathClick,
  onAddToUserListClick,
  editMenu,
  inLearningPath,
  inUserList,
  draggable,
  headingLevel = 6,
}) => {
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

  if (!resource) {
    return null
  }

  const prices = getLearningResourcePrices(resource)
  const certificatePrice = prices.certificate.display
  /**
   * Pairs href with pushUrl and onLinkClick, which arrive here as independent
   * optionals but are a discriminated set on the Title component.
   */
  const linkTarget: LinkTargetProps = href
    ? { href, pushUrl, onClick: onLinkClick }
    : {}

  return (
    <ListCardCondensed
      as="article"
      aria-label={`${resource.resource_category}: ${resource.title}`}
      forwardClicksToLink
      className={className}
      draggable={draggable}
    >
      <ListCardCondensed.Info>
        <>
          <span>{resource.resource_category}</span>
          {resource.certification && (
            <ListCertificate>
              <RiAwardFill />
              <CertificateGenericLabel>
                Certificate{certificatePrice ? ":" : ""}
              </CertificateGenericLabel>
              <CertificateTypeName>
                {resource.certification_type?.name || "Certificate"}
                {certificatePrice ? ":" : ""}
              </CertificateTypeName>
              {certificatePrice ? " " : ""}
              {certificatePrice}
            </ListCertificate>
          )}
          {prices.course.display && (
            <ListPrice>{prices.course.display}</ListPrice>
          )}
        </>
      </ListCardCondensed.Info>
      <ListCardCondensed.Title
        {...linkTarget}
        lang={getResourceLanguage(resource)}
        role="heading"
        aria-level={headingLevel}
      >
        {resource.title}
      </ListCardCondensed.Title>
      <ListCardCondensed.Actions>
        {onAddToLearningPathClick && (
          <ListCardCondensed.Action
            edge="circular"
            size="small"
            {...actionVariant(inLearningPath)}
            aria-label="Add to Learning Path"
            onClick={(event) => onAddToLearningPathClick(event, resource.id)}
          >
            <RiMenuAddLine aria-hidden />
          </ListCardCondensed.Action>
        )}
        {onAddToUserListClick && (
          <ListCardCondensed.Action
            edge="circular"
            size="small"
            {...actionVariant(inUserList)}
            aria-label={`Bookmark ${resource.resource_category}`}
            onClick={(event) => onAddToUserListClick(event, resource.id)}
          >
            {inUserList ? (
              <RiBookmarkFill aria-hidden />
            ) : (
              <RiBookmarkLine aria-hidden />
            )}
          </ListCardCondensed.Action>
        )}
        {editMenu}
      </ListCardCondensed.Actions>
      <ListCardCondensed.Footer>
        <BorderSeparator>
          <Count resource={resource} />
          <StartDate resource={resource} />
          <Format resource={resource} />
        </BorderSeparator>
      </ListCardCondensed.Footer>
    </ListCardCondensed>
  )
}

export { LearningResourceListCardCondensed }
export type { LearningResourceListCardCondensedProps }
