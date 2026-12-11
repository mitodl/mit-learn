import React from "react"
import styled from "@emotion/styled"
import { RiMenuAddLine, RiBookmarkLine, RiBookmarkFill } from "@remixicon/react"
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
import { BaseLearningResourceCard } from "../BaseLearningResourceCard/BaseLearningResourceCard"
import type { ActionButtonInfo } from "../BaseLearningResourceCard/BaseLearningResourceCard"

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
    return <BaseLearningResourceCard isLoading className={className} />
  }

  if (!resource) {
    return null
  }

  const prices = getLearningResourcePrices(resource)
  const anytime = showStartAnytime(resource)
  const startDate = getBestResourceStartDate(resource)
  const formattedDate = anytime
    ? "Anytime"
    : startDate && <LocalDate date={startDate} format="MMMM DD, YYYY" />

  const actions: ActionButtonInfo[] = []

  if (onAddToLearningPathClick) {
    actions.push({
      onClick: (event) => onAddToLearningPathClick(event, resource.id),
      "aria-label": "Add to Learning Path",
      filled: inLearningPath,
      icon: <RiMenuAddLine aria-hidden />,
    })
  }

  if (onAddToUserListClick) {
    actions.push({
      onClick: (event) => onAddToUserListClick(event, resource.id),
      "aria-label": `Bookmark ${resource.resource_category}`,
      filled: inUserList,
      icon: inUserList ? (
        <RiBookmarkFill aria-hidden />
      ) : (
        <RiBookmarkLine aria-hidden />
      ),
    })
  }

  const footerContent = (
    <BorderSeparator>
      <Count resource={resource} />
      <StartDate resource={resource} />
      <Format resource={resource} />
    </BorderSeparator>
  )

  return (
    <BaseLearningResourceCard
      className={className}
      href={href}
      pushUrl={pushUrl}
      onLinkClick={onLinkClick}
      headingLevel={headingLevel}
      title={resource.title}
      resourceType={resource.resource_category}
      resourcePrice={prices.course.display}
      certificatePrice={prices.certificate.display}
      hasCertificate={resource.certification}
      certificateTypeName={resource.certification_type?.name}
      startLabel="Starts:"
      startDate={formattedDate}
      actions={actions}
      lang={getResourceLanguage(resource)}
      ariaLabel={`${resource.resource_category}: ${resource.title}`}
      footerContent={footerContent}
      draggable={draggable}
      editMenu={editMenu}
    />
  )
}

export { LearningResourceListCardCondensed }
export type { LearningResourceListCardCondensedProps }
