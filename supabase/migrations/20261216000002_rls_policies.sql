-- 1. Ensure RLS is enabled on all tables
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.businesses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.services ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.staff ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.availability_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.blackout_dates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.booking_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

-- 2. Profiles Policies
CREATE POLICY "Users can view their own profile"
  ON public.profiles FOR SELECT
  USING (auth.uid() = id);

CREATE POLICY "Users can update their own profile"
  ON public.profiles FOR UPDATE
  USING (auth.uid() = id);

-- 3. Businesses Policies (Public read for active businesses; Merchants manage their own)
CREATE POLICY "Anyone can view active businesses"
  ON public.businesses FOR SELECT
  USING (is_active = TRUE OR owner_id = auth.uid());

CREATE POLICY "Merchants can insert their own businesses"
  ON public.businesses FOR INSERT
  WITH CHECK (auth.uid() = owner_id);

CREATE POLICY "Merchants can update their own businesses"
  ON public.businesses FOR UPDATE
  USING (auth.uid() = owner_id);

-- 4. Services Policies
CREATE POLICY "Anyone can view active services"
  ON public.services FOR SELECT
  USING (
    is_active = TRUE
    OR EXISTS (
      SELECT 1 FROM public.businesses b
      WHERE b.id = services.business_id AND b.owner_id = auth.uid()
    )
  );

CREATE POLICY "Merchants can manage services of their businesses"
  ON public.services FOR ALL
  USING (
    EXISTS (
      SELECT 1 FROM public.businesses b
      WHERE b.id = services.business_id AND b.owner_id = auth.uid()
    )
  );

-- 5. Staff Policies
CREATE POLICY "Anyone can view active staff"
  ON public.staff FOR SELECT
  USING (
    is_active = TRUE
    OR EXISTS (
      SELECT 1 FROM public.businesses b
      WHERE b.id = staff.business_id AND b.owner_id = auth.uid()
    )
  );

CREATE POLICY "Merchants can manage staff of their businesses"
  ON public.staff FOR ALL
  USING (
    EXISTS (
      SELECT 1 FROM public.businesses b
      WHERE b.id = staff.business_id AND b.owner_id = auth.uid()
    )
  );

-- 6. Availability Rules & Blackout Dates Policies
CREATE POLICY "Anyone can view availability rules"
  ON public.availability_rules FOR SELECT
  USING (TRUE);

CREATE POLICY "Merchants can manage availability rules"
  ON public.availability_rules FOR ALL
  USING (
    EXISTS (
      SELECT 1 FROM public.businesses b
      WHERE b.id = availability_rules.business_id AND b.owner_id = auth.uid()
    )
  );

CREATE POLICY "Anyone can view blackout dates"
  ON public.blackout_dates FOR SELECT
  USING (TRUE);

CREATE POLICY "Merchants can manage blackout dates"
  ON public.blackout_dates FOR ALL
  USING (
    EXISTS (
      SELECT 1 FROM public.businesses b
      WHERE b.id = blackout_dates.business_id AND b.owner_id = auth.uid()
    )
  );

-- 7. Bookings Policies (Customers see/create theirs; Merchants see/update theirs)
CREATE POLICY "Customers and merchants can view relevant bookings"
  ON public.bookings FOR SELECT
  USING (
    customer_id = auth.uid()
    OR EXISTS (
      SELECT 1 FROM public.businesses b
      WHERE b.id = bookings.business_id AND b.owner_id = auth.uid()
    )
  );

CREATE POLICY "Authenticated customers can create bookings"
  ON public.bookings FOR INSERT
  WITH CHECK (customer_id = auth.uid());

CREATE POLICY "Customers and merchants can update relevant bookings"
  ON public.bookings FOR UPDATE
  USING (
    customer_id = auth.uid()
    OR EXISTS (
      SELECT 1 FROM public.businesses b
      WHERE b.id = bookings.business_id AND b.owner_id = auth.uid()
    )
  );

-- 8. Booking Items Policies
CREATE POLICY "Users can view items of accessible bookings"
  ON public.booking_items FOR SELECT
  USING (
    EXISTS (
      SELECT 1 FROM public.bookings bk
      LEFT JOIN public.businesses b ON b.id = bk.business_id
      WHERE bk.id = booking_items.booking_id
        AND (bk.customer_id = auth.uid() OR b.owner_id = auth.uid())
    )
  );

CREATE POLICY "Customers can insert items for their bookings"
  ON public.booking_items FOR INSERT
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.bookings bk
      WHERE bk.id = booking_items.booking_id AND bk.customer_id = auth.uid()
    )
  );

-- 9. Payments Policies (Read-only for customer/merchant; writes via server service_role)
CREATE POLICY "Users can view payments for their bookings"
  ON public.payments FOR SELECT
  USING (
    EXISTS (
      SELECT 1 FROM public.bookings bk
      LEFT JOIN public.businesses b ON b.id = bk.business_id
      WHERE bk.id = payments.booking_id
        AND (bk.customer_id = auth.uid() OR b.owner_id = auth.uid())
    )
  );

-- 10. Audit Logs Policies (Read-only for actor; writes via server service_role)
CREATE POLICY "Actors can view their own audit logs"
  ON public.audit_logs FOR SELECT
  USING (actor_id = auth.uid());