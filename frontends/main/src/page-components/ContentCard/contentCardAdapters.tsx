import React from "react"
import { RiAwardLine } from "@remixicon/react"
import { ResourceTypeEnum } from "api"
import type { LearningResource } from "api"
import type { EventFeedItem } from "api/v0"
import { learningResourceCardContent } from "../ResourceCard/learningResourceCardContent"
import type { PricePanel } from "../ResourceCardView/ResourceCardView"
import type { ContentCardContent, Price, Visual } from "./ContentCard"

/**
 * The price panel `learningResourceCardContent` builds, as a generic price:
 * the certificate and license become badges. A panel with no lines means the
 * resource has no price at all.
 */
const toPrice = (panel: PricePanel): Price | undefined => {
  if (!panel.primary && !panel.certificate && !panel.license) return undefined
  const badges: Price["badges"] = []
  if (panel.certificate) {
    badges.push({
      text: panel.certificatePrice
        ? `${panel.certificate}: ${panel.certificatePrice}`
        : panel.certificate,
      icon: <RiAwardLine aria-hidden />,
    })
  }
  if (panel.license) badges.push({ text: panel.license })
  return {
    amount: panel.primary ?? "",
    badges,
    emphasis: panel.tone === "dark" ? "strong" : "subtle",
  }
}

/** What a learning resource shows, from the same function resource cards use. */
const learningResourceContent = (
  resource: LearningResource,
): ContentCardContent => {
  const card = learningResourceCardContent(resource)
  let visual: Visual
  if (!card.imageSrc && card.placeholderDetails) {
    visual = { kind: "text", ...card.placeholderDetails }
  } else if (!card.imageSrc && card.placeholderIcon) {
    visual = { kind: "icon", icon: card.placeholderIcon }
  } else {
    visual = {
      kind: "image",
      src: card.imageSrc,
      playable: resource.resource_type === ResourceTypeEnum.Video,
    }
  }
  return {
    title: card.title,
    href: resource.learn_url,
    eyebrow: card.typeLabel,
    subtitle: card.parentCourseName && `From ${card.parentCourseName}`,
    details: card.metadata,
    visual,
    price: toPrice(card.price),
    lang: card.lang,
  }
}

/** What an event from the news and events feed shows. */
const eventContent = (item: EventFeedItem): ContentCardContent => {
  const date = item.event_details?.event_datetime
  const location = item.event_details?.location?.join(", ")
  return {
    title: item.title,
    href: item.url,
    eyebrow: "Event",
    visual: date ? { kind: "date", date } : undefined,
    details: location ? [{ label: "Where", value: location }] : undefined,
  }
}

export { learningResourceContent, eventContent, toPrice }
