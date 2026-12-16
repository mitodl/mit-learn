import React from "react"
import { RiBookmarkFill, RiBookmarkLine, RiMenuAddLine } from "@remixicon/react"
import type { LearningResourceListCardCondensedProps } from "ol-components"
import type { LearningResource } from "api"
import { MenuCheckIcon } from "./MenuCheckIcon"

type ResourceIdCallback = NonNullable<
  LearningResourceListCardCondensedProps["onAddToUserListClick"]
>

type ResourceCardAction = {
  /** Says the state too: "Bookmark: …" or "Bookmarked: …". */
  label: string
  icon: React.ReactNode
  /** The resource is already in the list this action adds it to. */
  filled: boolean
  /** Each action opens a dialog, or for signed-out users a sign-up popover. */
  popup: "dialog"
  onClick: React.MouseEventHandler<HTMLButtonElement>
}

/**
 * The buttons a learning resource's card has: Add to Learning Path for
 * learning path editors, then the bookmark. A null callback leaves its button
 * out. Shared by `ResourceCard` and `ResourceSummaryCard`, so their labels,
 * icons and state stay the same.
 */
const resourceCardActions = ({
  resource,
  inLearningPath,
  inUserList,
  onAddToLearningPathClick,
  onAddToUserListClick,
}: {
  resource: LearningResource
  inLearningPath?: boolean
  inUserList?: boolean
  onAddToLearningPathClick: ResourceIdCallback | null
  onAddToUserListClick: ResourceIdCallback | null
}): ResourceCardAction[] => {
  const actions: ResourceCardAction[] = []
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
      popup: "dialog",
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
      popup: "dialog",
      onClick: (event) => onAddToUserListClick(event, resource.id),
    })
  }
  return actions
}

export { resourceCardActions }
export type { ResourceCardAction, ResourceIdCallback }
