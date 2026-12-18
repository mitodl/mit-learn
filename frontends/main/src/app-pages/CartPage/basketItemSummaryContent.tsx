import React from "react"
import { RiAwardLine } from "@remixicon/react"
import type { BasketItemWithProduct } from "@mitodl/mitxonline-api-axios/v0"
import type {
  CourseWithCourseRunsSerializerV2,
  V2ProgramDetail,
} from "@mitodl/mitxonline-api-axios/v2"
import { DisplayModeEnum } from "@mitodl/mitxonline-api-axios/v2"
import { startsMetadata } from "@/page-components/ResourceCardView/ResourceCardView"
import type { SummaryCardContent } from "@/page-components/SummaryCard/SummaryCard"
import { runStartsAnytime } from "@/app-pages/ProductPages/courseRun"
import { formatMoney } from "@/app-pages/ReceiptPage/receiptUtils"
import { coursePageView, programPageView } from "@/common/urls"

/** The basket item's name: its course's or program's title. */
const productTitle = (item: BasketItemWithProduct): string => {
  const purchasable = item.product.purchasable_object
  switch (purchasable?.type) {
    case "courserun":
      return purchasable.course.title
    case "program":
      return purchasable.title
    default:
      return item.product.description
  }
}

/**
 * Whether Learn has a page for the course or program, as MITx Online's
 * `has_live_product_page` decides; Learn's product pages 404 without one. v2
 * courses don't carry the course's own `live`, so a course checks only its
 * page and the Learn catalog.
 */
const hasLiveProductPage = (
  resource: CourseWithCourseRunsSerializerV2 | V2ProgramDetail,
): boolean =>
  "courseruns" in resource
    ? Boolean(resource.page?.live && resource.include_in_learn_catalog)
    : Boolean(
        resource.live &&
        resource.page?.live &&
        resource.page.include_in_learn_catalog,
      )

/**
 * The basket's one item as a summary card, linking to the item's page only
 * when that page is live. The item doesn't carry all the card needs (the
 * course's `readable_id`, a program's `display_mode`, whether a run is
 * self-paced), so the card is built from the item's course or program. A
 * course run's start is that run's, not the course's best run's.
 *
 * The price is the basket's, with the certificate track as its badge: the
 * learner is buying the track, so the card never reads "Free".
 */
const basketItemSummaryContent = (
  item: BasketItemWithProduct,
  resource: CourseWithCourseRunsSerializerV2 | V2ProgramDetail,
): SummaryCardContent => {
  const price = {
    amount: formatMoney(item.product.price),
    badges: [
      {
        text: "Certificate track",
        icon: <RiAwardLine aria-hidden />,
        strong: true,
      },
    ],
  }
  const live = hasLiveProductPage(resource)
  const visual = {
    kind: "image" as const,
    src: resource.page?.feature_image_src || null,
  }
  if ("courseruns" in resource) {
    const purchasable = item.product.purchasable_object
    const run = resource.courseruns.find((r) => r.id === purchasable?.id)
    return {
      title: productTitle(item),
      href: live ? coursePageView(resource.readable_id) : undefined,
      eyebrow: "Course",
      details: run
        ? startsMetadata(runStartsAnytime(run), run.start_date)
        : undefined,
      visual,
      price,
    }
  }
  return {
    title: productTitle(item),
    href: live
      ? programPageView({
          readable_id: resource.readable_id,
          display_mode: resource.display_mode,
        })
      : undefined,
    eyebrow:
      resource.display_mode === DisplayModeEnum.Course ? "Course" : "Program",
    details: startsMetadata(
      resource.availability === "anytime",
      resource.start_date,
    ),
    visual,
    price,
  }
}

export { basketItemSummaryContent, productTitle }
