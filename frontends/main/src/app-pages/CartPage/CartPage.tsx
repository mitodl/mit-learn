"use client"

import React from "react"
import { useQuery } from "@tanstack/react-query"
import { Container, Link, Skeleton, styled } from "ol-components"
import { Alert } from "@mitodl/smoot-design"
import { basketQueries } from "api/mitxonline-hooks/baskets"
import { SEARCH } from "@/common/urls"
import CartProduct from "./CartProduct"
import OrderSummary from "./OrderSummary"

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

const CartPage: React.FC = () => {
  const basketQuery = useQuery(basketQueries.current())
  const basket = basketQuery.data
  const item = basket?.basket_items[0]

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
    if (!basket || !item) {
      return (
        <>
          <EmptyMessage>Your cart is empty.</EmptyMessage>
          <Link href={SEARCH} color="red">
            Browse courses and programs
          </Link>
        </>
      )
    }
    return (
      <Columns>
        <Column>
          <CartProduct item={item} />
        </Column>
        <Column>
          <OrderSummary basket={basket} />
        </Column>
      </Columns>
    )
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
