import React from "react"
import { useQuery } from "@tanstack/react-query"
import { styled } from "ol-components"
import type { BasketItemWithProduct } from "@mitodl/mitxonline-api-axios/v0"
import { coursesQueries } from "api/mitxonline-hooks/courses"
import { programsQueries } from "api/mitxonline-hooks/programs"
import {
  SummaryCard,
  SummaryCardSkeleton,
} from "@/page-components/SummaryCard/SummaryCard"
import { formatMoney } from "@/app-pages/ReceiptPage/receiptUtils"
import {
  basketItemSummaryContent,
  productTitle,
} from "./basketItemSummaryContent"
import { ReceiptCard } from "@/app-pages/ReceiptPage/ReceiptCard"
import { CartCardHeading } from "./CartCard"

const FallbackRow = styled.div({
  display: "flex",
  justifyContent: "space-between",
  alignItems: "flex-start",
  gap: "16px",
})

const FallbackPrice = styled.p(({ theme }) => ({
  ...theme.typography.h5,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  whiteSpace: "nowrap",
}))

/** The basket item's course or program, which the card is built from. */
const useProductResource = (item: BasketItemWithProduct) => {
  const purchasable = item.product.purchasable_object
  const course = useQuery({
    ...coursesQueries.coursesList({
      id: purchasable?.type === "courserun" ? [purchasable.course.id] : [],
    }),
    enabled: purchasable?.type === "courserun",
  })
  const program = useQuery({
    ...programsQueries.programDetail({ id: String(purchasable?.id) }),
    enabled: purchasable?.type === "program",
  })
  switch (purchasable?.type) {
    case "courserun":
      return {
        isLoading: course.isLoading,
        resource: course.data?.results[0],
      }
    case "program":
      return { isLoading: program.isLoading, resource: program.data }
    default:
      return { isLoading: false, resource: undefined }
  }
}

/**
 * The basket's one item, at the basket's price, as a summary card in a region
 * named by its title. The card is built from the item's course or program, so
 * without one (it failed to load or wasn't found, or the item is neither) the
 * item shows as its title and price alone.
 */
const CartProduct: React.FC<{ item: BasketItemWithProduct }> = ({ item }) => {
  const { isLoading, resource } = useProductResource(item)
  const title = productTitle(item)

  const content = () => {
    if (isLoading) return <SummaryCardSkeleton layout="row-compact" />
    if (resource) {
      return (
        <SummaryCard
          {...basketItemSummaryContent(item, resource)}
          layout="row-compact"
          frame="box"
          headingLevel={2}
        />
      )
    }
    return (
      <ReceiptCard>
        <FallbackRow>
          <CartCardHeading>{title}</CartCardHeading>
          <FallbackPrice>{formatMoney(item.product.price)}</FallbackPrice>
        </FallbackRow>
      </ReceiptCard>
    )
  }
  return <section aria-label={title}>{content()}</section>
}

export default CartProduct
