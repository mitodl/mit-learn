"use client"

import React from "react"
import { useQuery } from "@tanstack/react-query"
import { Container, Link, Skeleton, styled } from "ol-components"
import { Alert } from "@mitodl/smoot-design"
import type { BasketWithProduct } from "@mitodl/mitxonline-api-axios/v0"
import { basketQueries, useAddDiscount } from "api/mitxonline-hooks/baskets"
import type { EnrollmentTarget } from "api/mitxonline-hooks/enrollment"
import { SILENCE_ERROR_TOAST } from "api/mutation-meta"
import { SEARCH } from "@/common/urls"
import CartProduct from "./CartProduct"
import OrderSummary from "./OrderSummary"
import CartAddress, { useCartAddress } from "./CartAddress"
import CartPayment from "./CartPayment"
import CheckoutNoticeAlert from "./CheckoutNotice"
import useCartCheckout from "./useCartCheckout"

const Background = styled.div(({ theme }) => ({
  backgroundColor: theme.custom.colors.lightGray1,
  minHeight: "100%",
}))

const PageContainer = styled(Container)(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
  paddingTop: "64px",
  paddingBottom: "64px",
  [theme.breakpoints.down("sm")]: {
    paddingTop: "32px",
    paddingBottom: "32px",
  },
}))

const PageHeading = styled.h1(({ theme }) => ({
  ...theme.typography.h3,
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("sm")]: theme.typography.h5,
}))

/**
 * Two columns on desktop with the summary on the right; one column on mobile
 * with the product first.
 */
const Columns = styled.div(({ theme }) => ({
  display: "grid",
  gap: "24px",
  gridTemplateColumns: "minmax(0, 1fr)",
  alignItems: "start",
  [theme.breakpoints.up("md")]: {
    gridTemplateColumns: "minmax(0, 825fr) minmax(0, 411fr)",
  },
}))

const Column = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

const EmptyMessage = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  margin: 0,
}))

/** What the export compliance check is run for. */
const enrollmentTarget = (
  basket: BasketWithProduct,
): EnrollmentTarget | null => {
  const purchasable = basket.basket_items[0]?.product.purchasable_object
  switch (purchasable?.type) {
    case "courserun":
      return { type: "course_run", id: purchasable.id }
    case "program":
      return { type: "program", id: purchasable.id }
    default:
      return null
  }
}

const CartContents: React.FC<{ basket: BasketWithProduct }> = ({ basket }) => {
  const target = enrollmentTarget(basket)
  const address = useCartAddress()
  const checkout = useCartCheckout({ basket, address })
  const addDiscount = useAddDiscount({ meta: SILENCE_ERROR_TOAST })
  // Checkout pays for the price on screen, so it waits for a code in flight.
  const busy = checkout.pending || addDiscount.isPending
  return (
    <>
      <CheckoutNoticeAlert checkout={checkout} />
      <Columns>
        <Column>
          <CartProduct item={basket.basket_items[0]} />
          <CartAddress
            address={address}
            target={target}
            busy={busy}
            onContinue={checkout.start}
          />
        </Column>
        <Column>
          {/* A code waits for the form's save, which can change the tax. */}
          <OrderSummary
            basket={basket}
            addDiscount={addDiscount}
            disabled={checkout.pending || address.formBusy}
          />
          {address.view && address.view !== "declined" ? (
            <CartPayment
              checkout={checkout}
              address={address}
              disabled={addDiscount.isPending}
              paymentDue={Number(basket.grand_total) > 0}
            />
          ) : null}
        </Column>
      </Columns>
    </>
  )
}

const CartPage: React.FC = () => {
  const basketQuery = useQuery(basketQueries.current())
  const basket = basketQuery.data

  const content = () => {
    if (basketQuery.isLoading) {
      return <Skeleton variant="rectangular" height="240px" />
    }
    // A failed refetch keeps the basket it had, and the page with it.
    if (basketQuery.isError && !basket) {
      return (
        <Alert severity="error">
          We couldn't load your cart. Please refresh the page to try again.
        </Alert>
      )
    }
    if (!basket?.basket_items.length) {
      return (
        <>
          <EmptyMessage>Your cart is empty.</EmptyMessage>
          <Link href={SEARCH} color="red">
            Browse courses and programs
          </Link>
        </>
      )
    }
    return <CartContents basket={basket} />
  }

  return (
    <Background>
      <PageContainer>
        <PageHeading>Cart</PageHeading>
        {content()}
      </PageContainer>
    </Background>
  )
}

export default CartPage
