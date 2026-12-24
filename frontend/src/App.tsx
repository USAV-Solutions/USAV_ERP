import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './hooks/useAuth'
import Login from './pages/Login'
import SeaTalkCallback from './pages/SeaTalkCallback'
import Dashboard from './pages/Dashboard'
import TaskCalendar from './pages/TaskCalendar'
import OrbitMail from './pages/OrbitMail'
import WarehouseOps from './pages/WarehouseOps'
import WarehouseScan from './pages/WarehouseScan'
import InventoryManagement from './pages/InventoryManagement'
import ProductListings from './pages/ProductListings'
import CreateEbayListing from './pages/CreateEbayListing'
import ListingGraphPage from './pages/ListingGraphPage'
import OrdersManagement from './pages/OrdersManagement'
import ReturnsManagement from './pages/ReturnsManagement'
import PurchasingManagement from './pages/PurchasingManagement'
import AccountingReports from './pages/accounting/AccountingReports'
import BankConversion from './pages/accounting/BankConversion'
import UserManagement from './pages/UserManagement'
import OrganizationStudio from './pages/admin/OrganizationStudio'
import Layout from './components/common/Layout'
import RoleGuard from './components/guards/RoleGuard'
import PhotoStation from './pages/PhotoStation'
import EndOfDayVerification from './pages/EndOfDayVerification'
import PhotoStationDiagnostics from './pages/PhotoStationDiagnostics'


function HomeRedirect() {
  const { user } = useAuth()
  if (user?.role === 'PACKER') {
    return <Navigate to="/scan/photo-station" replace />
  }
  return <Dashboard />
}

function App() {
  const { isAuthenticated } = useAuth()

  return (
    <Routes>
      {/* Public Routes */}
      <Route
        path="/login"
        element={isAuthenticated ? <Navigate to="/" replace /> : <Login />}
      />
      <Route path="/auth/seatalk/callback" element={<SeaTalkCallback />} />

      {/* Protected Routes */}
      <Route
        element={
          <RoleGuard allowedRoles={['ADMIN', 'WAREHOUSE_OP', 'PACKER', 'SALES_REP', 'ACCOUNTANT']}>
            <Layout />
          </RoleGuard>
        }
      >
        <Route path="/" element={<HomeRedirect />} />
        <Route path="/tasks" element={<TaskCalendar />} />
        <Route path="/mail" element={<OrbitMail />} />

        {/* Warehouse & Scanner Routes */}
        <Route element={<RoleGuard allowedRoles={['ADMIN', 'WAREHOUSE_OP', 'PACKER']} />}>
          <Route path="/warehouse/ops" element={<WarehouseOps />} />
          <Route path="/scan" element={<WarehouseScan />} />
          <Route path="/scan/photo-station" element={<PhotoStation />} />
          <Route path="/scan/photo-station/test-diagnostics" element={<PhotoStationDiagnostics />} />
          <Route path="/scan/end-of-day" element={<EndOfDayVerification />} />
        </Route>

        {/* Catalog Routes */}
        <Route element={<RoleGuard allowedRoles={['ADMIN', 'SALES_REP']} />}>
          <Route path="/catalog/inventory" element={<InventoryManagement />} />
          <Route path="/catalog/listings/active" element={<ProductListings />} />
          <Route path="/catalog/listings/create" element={<CreateEbayListing />} />
          <Route path="/catalog/listings/graph" element={<ListingGraphPage />} />
        </Route>

        {/* Orders Routes */}
        <Route element={<RoleGuard allowedRoles={['ADMIN', 'SALES_REP', 'WAREHOUSE_OP', 'PACKER']} />}>
          <Route path="/orders" element={<OrdersManagement />} />
          <Route path="/returns" element={<ReturnsManagement />} />
          <Route path="/purchasing" element={<PurchasingManagement />} />
        </Route>

        {/* Accounting Routes */}
        <Route element={<RoleGuard allowedRoles={['ADMIN', 'ACCOUNTANT']} />}>
          <Route path="/accounting/reports" element={<AccountingReports />} />
          <Route path="/accounting/bank-convert" element={<BankConversion />} />
        </Route>

        {/* Admin Routes */}
        <Route element={<RoleGuard allowedRoles={['ADMIN']} requiredPermission="org.admin" moduleKey="admin" />}>
          <Route path="/admin/organization" element={<OrganizationStudio />} />
          <Route path="/admin/users" element={<UserManagement />} />
        </Route>
      </Route>

      {/* Catch all */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App
