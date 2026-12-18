import React from "react"
import type { Metadata } from "next"
import { Permission } from "api/hooks/user"
import { standardizeMetadata } from "@/common/metadata"
import { FeatureFlags } from "@/common/feature_flags"
import FeatureFlagGate from "@/components/FeatureFlagGate/FeatureFlagGate"
import RestrictedRoute from "@/components/RestrictedRoute/RestrictedRoute"
import CartPage from "@/app-pages/CartPage/CartPage"

export const metadata: Metadata = standardizeMetadata({
  title: "Cart",
  robots: { index: false },
})

/**
 * The flag gate wraps the sign-in check, so a signed-out visitor without the
 * flag sees not-found rather than a login page.
 */
const Page: React.FC = () => (
  <FeatureFlagGate flag={FeatureFlags.LearnCart}>
    <RestrictedRoute requires={Permission.Authenticated}>
      <CartPage />
    </RestrictedRoute>
  </FeatureFlagGate>
)

export default Page
