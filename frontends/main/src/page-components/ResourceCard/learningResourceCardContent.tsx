import React from "react"
import { RiFileCopy2Line } from "@remixicon/react"
import { VisuallyHidden } from "@mitodl/smoot-design"
import { CourseResourceCertificationTypeCodeEnum, ResourceTypeEnum } from "api"
import type { LearningResource } from "api"
import {
  formatDuration,
  formattedParentCourseName,
  getBestResourceStartDate,
  getLearningResourcePrices,
  getResourceLanguage,
  isPracticeProblem,
  resourceContentFilesImageSrc,
  showStartAnytime,
} from "ol-utilities"
import { freePanel, startsMetadata } from "../ResourceCardView/ResourceCardView"
import type {
  MetadataItem,
  PricePanel,
  ResourceCardContent,
} from "../ResourceCardView/ResourceCardView"

/** "Starts: Anytime", the start date, or nothing. */
const starts = (resource: LearningResource): MetadataItem[] =>
  startsMetadata(showStartAnytime(resource), getBestResourceStartDate(resource))

/** "Online", "In person", ... from the first delivery method. */
const format = (resource: LearningResource): MetadataItem[] => {
  const name = resource.delivery?.[0]?.name
  return name ? [{ label: "Format", value: name }] : []
}

/** "12 min" to see, "12 minutes" to hear, from an ISO-8601 duration. */
const duration = (value: string | null | undefined): MetadataItem[] => {
  const short = formatDuration(value ?? "")
  if (!short) return []
  return [
    {
      label: "Duration",
      value: (
        <>
          <span aria-hidden="true">{short}</span>
          <VisuallyHidden>{formatDuration(value ?? "", "long")}</VisuallyHidden>
        </>
      ),
    },
  ]
}

/** "Parts: 3"; nothing for 0. */
const count = (label: string, n: number): MetadataItem[] =>
  n ? [{ label, value: n }] : []

/**
 * The API can send a resource type newer than this client's enum; its card
 * shows no metadata. Typed `never` so a type the enum gains fails to compile
 * until `getMetadata` handles it.
 */
const unknownType = (_resource: never): MetadataItem[] => []

/**
 * Each type lists its own metadata, in order. Learning materials have no
 * format: every one is online, so it tells none apart.
 */
const getMetadata = (resource: LearningResource): MetadataItem[] => {
  switch (resource.resource_type) {
    case ResourceTypeEnum.Course:
    case ResourceTypeEnum.Program:
      return [...starts(resource), ...format(resource)]
    case ResourceTypeEnum.LearningPath:
      // shows 0, unlike `count`: an empty list is worth knowing about
      return [{ label: "Items", value: resource.learning_path.item_count }]
    case ResourceTypeEnum.Video:
      return duration(resource.video?.duration)
    case ResourceTypeEnum.PodcastEpisode:
      return duration(resource.podcast_episode.duration)
    case ResourceTypeEnum.Document:
      // only practice problems have metadata among documents
      return isPracticeProblem(resource)
        ? count("Parts", resource.practice_problem.parts.length)
        : []
    case ResourceTypeEnum.Podcast:
    case ResourceTypeEnum.VideoPlaylist:
      return []
    default:
      return unknownType(resource)
  }
}

/**
 * Only for resources with `certification`: others may have no type. A
 * certificate of completion reads plainly "Certificate"; other types keep
 * their name ("Professional Certificate").
 */
export const certificateType = (resource: LearningResource) =>
  resource.certification_type.code ===
  CourseResourceCertificationTypeCodeEnum.Completion
    ? "Certificate"
    : resource.certification_type.name || "Certificate"

const getPrice = (resource: LearningResource): PricePanel => {
  // a problem is something to practice, not something to buy or enroll in:
  // its card has no price panel
  if (isPracticeProblem(resource)) return { tone: "neutral" }
  const prices = getLearningResourcePrices(resource)
  if (!resource.free) {
    return {
      tone: "dark",
      // A range, a single amount, or "Paid" when no price is nonzero.
      primary: prices.course.display ?? undefined,
      certificate: resource.certification
        ? certificateType(resource)
        : undefined,
    }
  }
  const license = resource.license_cc ? "Open license" : undefined
  if (resource.certification) {
    return freePanel({
      certificate: certificateType(resource),
      certificatePrice: prices.certificate.display ?? undefined,
      license,
    })
  }
  return freePanel({ license })
}

/**
 * What a practice problem without a figure shows in its image's place: the
 * problem set it is from over its topic (or its number).
 */
const getPlaceholderDetails = (
  resource: LearningResource,
): ResourceCardContent["placeholderDetails"] => {
  if (!isPracticeProblem(resource)) return undefined
  const problem = resource.practice_problem
  const value =
    problem.topics[0] || (problem.number ? `Problem ${problem.number}` : "")
  if (!value) return undefined
  return { label: problem.document_title || undefined, value }
}

const learningResourceCardContent = (
  resource: LearningResource,
): ResourceCardContent => ({
  title: resource.title,
  typeLabel: resource.resource_category,
  parentCourseName: formattedParentCourseName(resource) ?? undefined,
  imageSrc: resource.image?.url ?? resourceContentFilesImageSrc(resource),
  placeholderDetails: getPlaceholderDetails(resource),
  placeholderIcon:
    resource.resource_type === ResourceTypeEnum.Document ? (
      <RiFileCopy2Line />
    ) : undefined,
  metadata: getMetadata(resource),
  price: getPrice(resource),
  lang: getResourceLanguage(resource),
})

export { learningResourceCardContent }
