"use client"

import React from "react"
import { Container, styled } from "ol-components"

const PageHeading = styled.h1(({ theme }) => ({
  ...theme.typography.h3,
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("sm")]: theme.typography.h5,
}))

const CartPage: React.FC = () => (
  <Container>
    <PageHeading>Cart</PageHeading>
  </Container>
)

export default CartPage
