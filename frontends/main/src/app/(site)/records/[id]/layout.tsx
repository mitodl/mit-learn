import React from "react"
import RestrictedRoute from "@/components/RestrictedRoute/RestrictedRoute"
import { Permission } from "api/hooks/user"

const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <RestrictedRoute requires={Permission.Authenticated}>
    {children}
  </RestrictedRoute>
)

export default Layout
