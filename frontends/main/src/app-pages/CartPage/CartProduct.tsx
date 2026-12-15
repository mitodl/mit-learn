import React, { useId } from "react"
import { useQuery } from "@tanstack/react-query"
import { Skeleton, styled } from "ol-components"
import type { BasketItemWithProduct } from "@mitodl/mitxonline-api-axios/v0"
import { coursesQueries } from "api/mitxonline-hooks/courses"
import { programsQueries } from "api/mitxonline-hooks/programs"
import { startsMetadata } from "@/page-components/ResourceCardView/ResourceCardView"
import {
  cardCertificateLabel,
  mitxOnlineCardContent,
} from "@/app-pages/ProductPages/MitxOnlineResourceCard"
import { runStartsAnytime } from "@/app-pages/ProductPages/courseRun"
import { formatMoney } from "@/app-pages/ReceiptPage/receiptUtils"
import { CartCard, CartCardHeading } from "./CartCard"

type ProductDetails = {
  typeLabel: string
  certificate?: string
  metadata: ReturnType<typeof startsMetadata>
}

const Row = styled.div({
  display: "flex",
  justifyContent: "space-between",
  alignItems: "flex-start",
  gap: "16px",
})

const Details = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const Labels = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.silverGrayDark,
  margin: 0,
  display: "flex",
  gap: "16px",
}))

const Metadata = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const Price = styled.p(({ theme }) => ({
  ...theme.typography.h5,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  whiteSpace: "nowrap",
}))

/**
 * The card's type label, certificate label and start line for the basket's
 * item. Basket products don't carry them, so they come from the course or
 * program, using the rules the catalog's cards use. A course run's start line
 * and certificate label are the run's, not the course's best run's. `details`
 * is null while loading, and when the course or program can't be loaded or no
 * longer lists the run.
 */
const useProductDetails = (
  item: BasketItemWithProduct,
): { details: ProductDetails | null; isLoading: boolean } => {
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

  if (purchasable?.type === "courserun") {
    const result = course.data?.results[0]
    const run = result?.courseruns.find((r) => r.id === purchasable.id)
    return {
      isLoading: course.isLoading,
      details:
        result && run
          ? {
              typeLabel: "Course",
              certificate: cardCertificateLabel(result, run.enrollment_modes),
              metadata: startsMetadata(runStartsAnytime(run), run.start_date),
            }
          : null,
    }
  }
  if (purchasable?.type === "program") {
    const card = program.data
      ? mitxOnlineCardContent({
          resourceType: "program",
          resource: program.data,
        })
      : null
    return {
      isLoading: program.isLoading,
      details: card
        ? {
            typeLabel: card.typeLabel,
            certificate: card.price.certificate,
            metadata: card.metadata,
          }
        : null,
    }
  }
  return { isLoading: false, details: null }
}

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

/** The basket's one item, at the basket's price. */
const CartProduct: React.FC<{ item: BasketItemWithProduct }> = ({ item }) => {
  const headingId = useId()
  const { details, isLoading } = useProductDetails(item)

  return (
    <CartCard aria-labelledby={headingId}>
      <Row>
        <Details>
          {isLoading ? <Skeleton variant="text" width="160px" /> : null}
          {details ? (
            <Labels>
              <span>{details.typeLabel}</span>
              {details.certificate ? <span>{details.certificate}</span> : null}
            </Labels>
          ) : null}
          <CartCardHeading id={headingId}>{productTitle(item)}</CartCardHeading>
          {details?.metadata.map(({ label, value }) => (
            <Metadata key={label}>
              {label}: {value}
            </Metadata>
          ))}
        </Details>
        <Price>{formatMoney(item.product.price)}</Price>
      </Row>
    </CartCard>
  )
}

export default CartProduct
