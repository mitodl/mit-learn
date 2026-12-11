import React, { useCallback, useMemo, useState } from "react"
import NiceModal from "@ebay/nice-modal-react"
import type { LearningResourceListCardCondensedProps } from "ol-components"
import { RiBookmarkFill, RiBookmarkLine, RiMenuAddLine } from "@remixicon/react"
import { MenuCheckIcon } from "./MenuCheckIcon"
import {
  ResourceCardSkeleton,
  ResourceCardView,
} from "../ResourceCardView/ResourceCardView"
import type {
  CardAction,
  CardLayoutProps,
  HeadingLevel,
  ResourceCardSize,
} from "../ResourceCardView/ResourceCardView"
import { learningResourceCardContent } from "./learningResourceCardContent"
import {
  AddToLearningPathDialog,
  AddToUserListDialog,
} from "../Dialogs/AddToListDialog"
import { resourceDrawerPushUrl } from "../LearningResourceDrawer/resourceDrawerPushUrl"
import { useUserMe } from "api/hooks/user"
import { LearningResource } from "api"
import { SignupPopover } from "../SignupPopover/SignupPopover"
import { useIsUserListMember } from "api/hooks/userLists"
import { useLearningResourceDetailSetCache } from "api/hooks/learningResources"
import { useIsLearningPathMember } from "api/hooks/learningPaths"

export const useResourceCard = (resource?: LearningResource | null) => {
  const { data: user } = useUserMe()
  const { data: inUserList } = useIsUserListMember(resource?.id)
  const { data: inLearningPath } = useIsLearningPathMember(resource?.id)

  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null)

  const handleClosePopover = useCallback(() => {
    setAnchorEl(null)
  }, [])

  const handleAddToLearningPathClick: LearningResourceListCardCondensedProps["onAddToLearningPathClick"] =
    useMemo(() => {
      if (user?.is_authenticated && user?.is_learning_path_editor) {
        return (event, resourceId: number) => {
          NiceModal.show(AddToLearningPathDialog, { resourceId })
        }
      }
      return null
    }, [user])

  const handleAddToUserListClick: LearningResourceListCardCondensedProps["onAddToUserListClick"] =
    useMemo(() => {
      if (!user) {
        return null
      }
      if (user.is_authenticated) {
        return (event, resourceId: number) => {
          NiceModal.show(AddToUserListDialog, { resourceId })
        }
      }
      return (event) => {
        setAnchorEl(event.currentTarget)
      }
    }, [user])

  const onClick = useLearningResourceDetailSetCache(resource)

  return {
    onClick,
    anchorEl,
    handleClosePopover,
    handleAddToLearningPathClick,
    handleAddToUserListClick,
    inUserList,
    inLearningPath,
  }
}

type HeadingElement = "h1" | "h2" | "h3" | "h4" | "h5" | "h6"

const subheadingMap: Record<HeadingElement, HeadingLevel> = {
  h1: 2,
  h2: 3,
  h3: 4,
  h4: 5,
  h5: 6,
  h6: 6,
}

type ResourceIdCallback = NonNullable<
  LearningResourceListCardCondensedProps["onAddToUserListClick"]
>

type CardWithActionsProps = {
  resource?: LearningResource | null
  isLoading?: boolean
  list?: boolean
  size?: ResourceCardSize
  className?: string
  headingLevel: HeadingLevel
  onLinkClick?: () => void
  onAddToLearningPathClick: ResourceIdCallback | null
  onAddToUserListClick: ResourceIdCallback | null
  inLearningPath?: boolean
  inUserList?: boolean
}

const CardWithActions: React.FC<CardWithActionsProps> = ({
  resource,
  isLoading,
  list,
  size,
  className,
  headingLevel,
  onLinkClick,
  onAddToLearningPathClick,
  onAddToUserListClick,
  inLearningPath,
  inUserList,
}) => {
  const layout: CardLayoutProps = list
    ? { layout: "responsive" }
    : { layout: "vertical", size }

  if (isLoading) {
    return <ResourceCardSkeleton className={className} {...layout} />
  }
  if (!resource) {
    return null
  }

  const actions: CardAction[] = []
  if (onAddToLearningPathClick) {
    actions.push({
      label: inLearningPath
        ? `In a learning path: ${resource.title}`
        : `Add to learning path: ${resource.title}`,
      filled: !!inLearningPath,
      icon: inLearningPath ? (
        <MenuCheckIcon aria-hidden />
      ) : (
        <RiMenuAddLine aria-hidden />
      ),
      onClick: (event) => onAddToLearningPathClick(event, resource.id),
    })
  }
  if (onAddToUserListClick) {
    actions.push({
      label: inUserList
        ? `Bookmarked: ${resource.title}`
        : `Bookmark: ${resource.title}`,
      filled: !!inUserList,
      icon: inUserList ? (
        <RiBookmarkFill aria-hidden />
      ) : (
        <RiBookmarkLine aria-hidden />
      ),
      onClick: (event) => onAddToUserListClick(event, resource.id),
    })
  }

  return (
    <ResourceCardView
      {...learningResourceCardContent(resource)}
      {...layout}
      /**
       * The resource's own page where it has one, else its drawer. Crawlers
       * follow this, so pointing it at the dedicated page is what stops the
       * drawer competing with that page for the same content. `pushUrl` below
       * is unaffected: a click still opens the drawer in place.
       */
      href={resource.learn_url}
      pushUrl={() => resourceDrawerPushUrl(resource)}
      onLinkClick={onLinkClick}
      actions={actions}
      headingLevel={headingLevel}
      className={className}
    />
  )
}

type ResourceCardProps = {
  resource?: LearningResource | null
  isLoading?: boolean
  /** A row in a list of results: horizontal when there is room. */
  list?: boolean
  size?: ResourceCardSize
  className?: string
  headingLevel?: HeadingLevel
  parentHeadingEl?: HeadingElement
  onCardClick?: () => void
}

/**
 * `ResourceCardView` for a learning resource, with builtin actions:
 *  - click opens the Resource Drawer
 *  - the bookmark opens the Add to List modal
 *    - for unauthenticated users, a popover prompts signup instead.
 *  - for learning path editors, a second action opens the Add to Learning
 *    Path modal
 */
const ResourceCard: React.FC<ResourceCardProps> = ({
  resource,
  isLoading,
  list,
  size,
  className,
  headingLevel,
  parentHeadingEl,
  onCardClick,
}) => {
  const {
    anchorEl,
    handleClosePopover,
    handleAddToLearningPathClick,
    handleAddToUserListClick,
    inUserList,
    inLearningPath,
    onClick,
  } = useResourceCard(resource)

  const composedOnClick = onCardClick
    ? () => {
        onClick?.()
        onCardClick()
      }
    : onClick

  return (
    <>
      <CardWithActions
        resource={resource}
        isLoading={isLoading}
        list={list}
        size={size}
        className={className}
        headingLevel={
          headingLevel ?? (parentHeadingEl ? subheadingMap[parentHeadingEl] : 6)
        }
        onLinkClick={composedOnClick}
        onAddToLearningPathClick={handleAddToLearningPathClick}
        onAddToUserListClick={handleAddToUserListClick}
        inLearningPath={inLearningPath}
        inUserList={inUserList}
      />
      <SignupPopover anchorEl={anchorEl} onClose={handleClosePopover} />
    </>
  )
}

export { ResourceCard }
export type { ResourceCardProps }
