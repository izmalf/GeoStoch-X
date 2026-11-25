"""
This code defines the inequalities used in the optimization model.
"""

# USED BY GEOSTOCH-X: every constraint below is built for each site. Each rule is marked
#   ACTIVE      kept in the GeoStoch-X model, or
#   SWITCHED OFF  deactivated by geostochx/model.py (NATIVE_CONSTRAINTS_OFF) and replaced there.
# Indices: (s, t, d) = node, hour, step length (1 h); (s_0, t_0, d_0) = the same path one hour earlier;
# (s_v, t_v, d_v) = the NH3-train decision for this hour; q = carrier (NH3); k = electrolyser type.
# Units: GJ/h for energy flows, GJ for the H2 buffer, t/h for NH3 after dividing by 18.8 GJ/t.
from pyomo.environ import Constraint  # Pyomo constraint type (Constraint.Skip = no constraint for this index)
from math import floor  # round down


def obj_bound(self):  # SWITCHED OFF. h2_plan's minimum output: annual output Y >= 1000 (in its own units)
    return self.Y >= 1000


def objective_function(self):  # h2_plan's objective: minimise Z (levelised cost). Deactivated by GeoStoch-X (it uses its own objective)
    return self.Z


def horizon_hours(self):  # number of hours in one path
    """Modelled hours; time runs from 0 to end_time_index inclusive."""
    return self.end_time_index + 1  # last hour index + 1 (e.g. 672)


def obj_constraint_2(self):  # SWITCHED OFF. Y = h2_plan's annual hydrogen output, discounted over the plant life:
    return self.Y == (
        (8760 / horizon_hours(self))  # scale the horizon to a year
        * self.amortisation_plant  # x annuity factor (output over the plant's life)
        * sum(  # summed over carriers:
            sum(
                self.leaf_nodes[s, t, d]  # leaf count of the node (27 at the root ... 1 in the last stage)
                * self.energy_vector_production_flux[(s_v, t_v, d_v), q]  # x NH3 made in that hour (GJ/h)
                * d  # x 1 hour
                for s, t, d, s_v, t_v, d_v in self.vector_set_time  # over every hour and node
            )
            / self.hydrogen_LHV  # / 120 GJ/t: hydrogen tonnes
            for q in self.vectors
        )
        / len(self.scenario)  # / 27 scenarios: equal-weight average over paths (output at the trains, not loaded onto ships)
    )


def obj_constraint(self):  # SWITCHED OFF. h2_plan's levelised cost as a product: 1000 x (CAPEX + mean OPEX) = Z x Y (non-convex)
    return (
        1000
        * (
            self.CAPEX  # annualised capital cost
            + sum(self.OPEX[s] for s in self.scenario) / len(self.scenario)  # + operating cost averaged over the scenarios
        )
        == self.Z * self.Y  # Z (cost per unit) x Y (output): a product of two variables
    )


def NPV(self):  # SWITCHED OFF. h2_plan's NPV objective: Z = CAPEX + mean OPEX - output x hydrogen price
    return (
        self.Z
        == self.CAPEX
        + sum(self.OPEX[s] for s in self.scenario) / len(self.scenario)  # mean operating cost
        - self.Y * self.hydrogen_price / 1000  # minus revenue (Y x hydrogen price)
    )


def energy_balance(self, s, t, d, s_v, t_v, d_v):  # SWITCHED OFF (replaced by GeoStoch-X's hexagon -> line -> port balance). Electricity balance each hour:
    bal = 0  # start from zero
    if self.wind:  # wind on:
        bal += (  # + wind: turbines x GJ/h per turbine x 0.97
            self.capacity_number_turbines
            * self.turbine_power[s, t, d]
            * self.turbine_efficiency
        )
    if self.solar:  # solar on:
        bal += self.capacity_solar * self.solar_power[s, t, d] * 0.0036  # + solar: MW x kW per MW x 0.0036 (kW -> GJ/h)
    if self.grid_wheel:  # wheeling on (not used):
        bal += self.energy_wheeled[s, t, d]  # + power wheeled through the grid
    bal -= self.energy_curtailed[s, t, d]  # - curtailed power
    bal -= sum(self.energy_electrolysers[s, t, d, k] for k in self.electrolysers)  # - electrolyser power
    bal -= sum(  # - NH3 train power
        self.energy_penalty_vector_production[(s_v, t_v, d_v), q]
        for q in self.vectors
    )
    bal -= self.energy_compression[s, t, d]  # - compressor power
    bal -= sum(  # - power to re-liquefy boil-off (0 for NH3)
        self.vector_storage_origin[s, t, d, q]
        * self.bol_rate[q]
        * self.bol_energy_penalty[q]
        * 1000
        for q in self.vectors
    )
    bal += self.energy_grid[s, t, d]  # + grid power (fixed at 0 in GeoStoch-X)
    bal += self.energy_HFC[s, t, d]  # + fuel cell power
    return bal == 0  # everything balances: no battery


def grid_wheel_lim(self, s, t, d, s0, t0, d0):  # grid wheeling limit (only built if wheeling is on; not in GeoStoch-X)
    if t % self.wheel_period.value <= t0 % self.wheel_period.value or t == self.end_time_index.value:  # at the end of each wheeling period (or of the horizon):
        expr = {(0, 0, 1): 0}  # running total of wheeled power along the path
        for s_o, t_o, d_o, s0_o, t0_o, d0_o in self.continuity_set:  # through the hours in order
            if t_o <= t:  # up to this hour
                expr[(s_o, t_o, d_o)] = (  # total so far = previous total + this hour's wheeling
                    expr[(s0_o, t0_o, d0_o)]
                    + self.energy_wheeled[s_o, t_o, d_o] * d_o
                )
        return expr[s, t, d] == 0  # wheeled power must net to zero over the period
    else:  # other hours:
        return Constraint.Skip  # no constraint


def fuel_cell_production_curve(self, s, t, d):  # ACTIVE. Fuel cell: electricity out = hydrogen burned x 0.6
    return (
        self.energy_HFC_flux[s, t, d] * self.fuel_cell_efficiency  # hydrogen burned (GJ/h) x efficiency
        - self.energy_HFC[s, t, d]  # - electricity produced
        == 0
    )


def fuel_cell_capacity(self, s, t, d):  # ACTIVE. Fuel cell output <= fuel cell size
    return self.energy_HFC[s, t, d] - self.capacity_HFC <= 0  # (power out - capacity <= 0)


def electrolyser_production(self, s, t, d):  # ACTIVE. Electrolysis: hydrogen made = electricity in x efficiency
    return (
        sum(  # summed over electrolyser types (one here):
            self.energy_electrolysers[s, t, d, k] * self.electrolyser_efficiency[k]  # power in x efficiency (0.499 on the 120 GJ/t basis, = Geo-X's 0.59 HHV)
            for k in self.electrolysers
        )
        - self.energy_gH2_flux[s, t, d]  # - hydrogen made (GJ/h)
        == 0
    )


def electrolyser_capacity(self, s, t, d, k):  # ACTIVE. Electrolyser power <= electrolyser size
    return self.energy_electrolysers[s, t, d, k] - self.capacity_electrolysers[k] <= 0  # (power in - capacity <= 0)


def grid_use_balance(self, s):  # ACTIVE (trivial here: grid power is fixed at 0). Net grid use over each path:
    expr = {(0, 0, 1): 0}  # running total, starting at 0 before the first hour
    for s_o, t_o, d_o, s0_o, t0_o, d0_o in self.continuity_set:  # through the hours in order
        expr[(s_o, t_o, d_o)] = (  # total so far = previous total + this hour's grid power x 1 h
            expr[(s0_o, t0_o, d0_o)] + self.energy_grid[s_o, t_o, d_o] * d_o
        )
    return expr[s, t_o, d_o] == self.net_grid[s]  # total at the end of the path (the loop's last hour) = net_grid of that scenario


def grid_use_limit(self, s):  # ACTIVE (trivial here). Grid limit:
    if self.grid_connection.value:  # grid connected: no limit
        return Constraint.Skip
    else:  # off-grid:
        return self.net_grid[s] <= 0  # net grid use <= 0


def compressor_balance(self, s, t, d):  # ACTIVE. Compressor electricity each hour:
    return (
        self.energy_compression[s, t, d]  # compressor power (GJ/h) =
        - sum(  # + 5.62 GJ per tonne of hydrogen from the electrolyser:
            self.electrolyser_compression_energy[k]  # GJ per tonne H2
            * (self.electrolyser_efficiency[k] / self.hydrogen_LHV)  # x (efficiency / 120 GJ/t) ...
            * self.energy_electrolysers[s, t, d, k]  # ... x electrolyser power = tonnes of H2 made per hour
            for k in self.electrolysers
        )
        - sum(  # + 2.14 GJ per tonne of hydrogen sent straight to the NH3 trains
            self.vector_compression_penalty[q]
            / self.hydrogen_LHV
            * self.energy_gh2_use[s, t, d, q]
            for q in self.vectors
        )
        - self.storage_compression_penalty  # + 4.79 GJ per tonne of hydrogen put into the buffer
        * (self.energy_gh2_in_store[s, t, d] / self.hydrogen_LHV)  # (GJ/h of H2 into the buffer / 120 = t/h)
        == 0  # (written as: compressor power - those terms = 0)
    )


def compression_limit(self, s, t, d):  # ACTIVE. Compressor power <= compressor power rating
    return self.energy_compression[s, t, d] - self.compression_capacity <= 0  # (power - rating <= 0)


def compressor_throughput_limit(self, s, t, d):  # ACTIVE. Compressor size in t H2/h >= hydrogen made in every hour (the size GeoStoch-X costs)
    """Compressor size as hydrogen throughput (t/h), the unit its cost is given in.

    compression_capacity is the compressor's electricity demand (GJ/h); dividing
    it by the hydrogen LHV does not give a hydrogen flow. Every tonne from the
    electrolysers passes through the compressor, so its size is the peak
    hydrogen production rate.
    """
    return self.energy_gH2_flux[s, t, d] / self.hydrogen_LHV - self.compressor_throughput <= 0  # H2 made (GJ/h) / 120 GJ/t - compressor throughput <= 0


def influent_hydrogen_balance(self, s, t, d):  # ACTIVE. Hydrogen leaving the compressor is either stored or sent straight to the trains:
    return (
        self.energy_gH2_flux[s, t, d] * self.compressor_effiency  # hydrogen made x 0.995 (compressor losses)
        - self.energy_gh2_in_store[s, t, d]  # - hydrogen into the buffer
        - sum(self.energy_gh2_use[s, t, d, q] for q in self.vectors)  # - hydrogen straight to the trains
        == 0  # = 0
    )


def hydrogen_storage_balance(self, s, t, d, s_0, t_0, d_0):  # SWITCHED OFF (replaced by GeoStoch-X's balance with a free start level). Buffer balance:
    return (
        self.gh2_storage[s, t, d]  # level now
        - self.gh2_storage[s_0, t_0, d_0]  # - level one hour earlier
        + (  # + (
            sum(self.energy_gh2_rem[s, t, d, q] for q in self.vectors)  # hydrogen taken out for the trains
            + self.energy_HFC_flux[s, t, d]  # + hydrogen burned in the fuel cell
            - self.energy_gh2_in_store[s, t, d]  # - hydrogen put in
        )
        * d  # ) x 1 hour
        == 0  # = 0 (the first hour is paired with itself, so it forces zero net flow in hour 0)
    )


def hydrogen_storage_balance_contiguity(self, s):  # SWITCHED OFF. The buffer ends every path at the level of the first hour
    return (
        self.gh2_storage[0, 0, 1]  # level in the first hour
        - self.gh2_storage[s, self.end_time_index.value, 1]  # - level in the last hour of path s
        == 0  # = 0
    )


def effluent_hydrogen_balance(self, s, t, d, s_v, t_v, d_v, q):  # ACTIVE. Hydrogen needed by the NH3 trains comes from the buffer or straight from the compressor:
    return (
        self.energy_vector_production_flux[(s_v, t_v, d_v), q]  # NH3 made (GJ/h) ...
        / self.vector_synthetic_efficiency[q]  # ... / 0.888 = hydrogen energy needed
        - self.energy_gh2_rem[s, t, d, q]  # - hydrogen from the buffer
        - self.energy_gh2_use[s, t, d, q]  # - hydrogen straight from the compressor
        == 0  # = 0
    )


def hydrogen_storage_limit(self, s, t, d):  # ACTIVE. Buffer level <= buffer size
    return self.gh2_storage[s, t, d] - self.capacity_gH2_storage <= 0  # (level - size <= 0)


def hydrogen_storage_lower_limit(self, s, t, d):  # ACTIVE. Buffer level >= 20 % of its size (minimum pressure)
    return 0.2 * self.capacity_gH2_storage - self.gh2_storage[s, t, d] <= 0  # (0.2 x size - level <= 0)


def vector_production_energy_balance(self, s, t, d, s_v, t_v, d_v, q):  # ACTIVE. Electricity used by the NH3 trains:
    return (
        self.energy_vector_production_flux[(s_v, t_v, d_v), q]  # NH3 made (GJ/h)
        * (self.vector_variable_energy_penalty[q] / self.vector_calorific_value[q])  # x 1.826 GJ per tonne / 18.8 GJ/t (electricity per GJ of NH3) ...
        * (1 - self.vector_fixed_energy_penalty[q])  # ... x (1 - 0.4): the 60 % that varies with output
        + self.number_active_trains[(s_v, t_v, d_v), q]  # + trains running
        * self.vector_fixed_energy_penalty[q]  # x 0.4: the share drawn whenever a train runs ...
        * self.vector_variable_energy_penalty[q]  # x 1.826 GJ/t ...
        * self.single_train_throughput_limit[q]  # x 114 t/h: 0.4 x full-load demand per running train (about 23 MW of 58 MW)
        - self.energy_penalty_vector_production[(s_v, t_v, d_v), q] == 0  # - train electricity (GJ/h) = 0
    )


def active_train_limit(self, s, t, d, s_v, t_v, d_v, q):  # SWITCHED OFF (replaced by gx_active_train_limit). Trains running <= the fixed maximum (5)
    return self.number_active_trains[(s_v, t_v, d_v), q] - self.capacity_vector_production[q] <= 0  # (running - maximum <= 0)


def vector_lower_production_limit(self, s, t, d, s_v, t_v, d_v, q):  # ACTIVE. Each running train makes at least 40 % of its size:
    return (
        self.single_train_throughput_limit[q]  # 114 t/h
        * self.minimum_process_throughput[q]  # x 0.4
        * self.number_active_trains[(s_v, t_v, d_v), q]  # x trains running
        - self.energy_vector_production_flux[(s_v, t_v, d_v), q] / self.vector_calorific_value[q]  # - NH3 made in t/h (GJ/h / 18.8)
        <= 0  # <= 0
    )


def vector_upper_production_limit(self, s, t, d, s_v, t_v, d_v, q):  # ACTIVE. NH3 made <= trains running x 114 t/h
    if q == "LH2":  # liquid hydrogen (not used):
        return (  # (also counts boil-off re-liquefaction)
            self.energy_vector_production_flux[(s_v, t_v, d_v), q] / self.vector_calorific_value[q]
            + self.vector_storage_origin[s, t, d, q] * self.bol_rate[q] * self.bol_energy_penalty[q] * 1000
            - self.single_train_throughput_limit[q] * self.number_active_trains[(s_v, t_v, d_v), q]
            <= 0
        )
    else:  # ammonia (GeoStoch-X):
        return (
            self.energy_vector_production_flux[(s_v, t_v, d_v), q] / self.vector_calorific_value[q]  # NH3 made in t/h
            - self.single_train_throughput_limit[q] * self.number_active_trains[(s_v, t_v, d_v), q]  # - 114 t/h x trains running
            <= 0  # <= 0
        )


def lower_ramping_limit(  # SWITCHED OFF (replaced by gx_ramp_down_limit). How fast output may fall:
    self, s, t, d, s_0, t_0, d_0, s_v, t_v, d_v, s_v0, t_v0, d_v0, q
):
    if floor(self.time_values[t] / self.vector_operating_duration) == 0:  # first hour: no earlier hour to compare with
        return Constraint.Skip  # no constraint
    elif self.relaxed_ramping:  # relaxed ramping (on):
        if self.ramp_down_limit[q] * self.vector_operating_duration * d_v >= 1:  # a train could drop to zero within the decision period anyway:
            return Constraint.Skip  # no constraint
        else:  # otherwise:
            return (  # (NH3 an hour earlier
                self.energy_vector_production_flux[(s_v0, t_v0, d_v0), q]
                - self.energy_vector_production_flux[(s_v, t_v, d_v), q]  # - NH3 now) in t/h
            ) / self.vector_calorific_value[q] - (  # must not exceed
                self.number_active_trains[(s_v, t_v, d_v), q]  # trains running now
                * self.single_train_throughput_limit[q]  # x 114 t/h
                * self.ramp_down_limit[q]  # x 0.25 per hour
                * self.vector_operating_duration  # x hours per decision (1)
                * d  # x step length (1 h)
            ) <= 0  # (so a running train can never be switched off quickly)
    else:  # not relaxed: the same limit without the decision-period term
        return (
            self.energy_vector_production_flux[(s_v0, t_v0, d_v0), q]
            - self.energy_vector_production_flux[(s_v, t_v, d_v), q]
        ) / self.vector_calorific_value[q] - (
            self.number_active_trains[(s_v, t_v, d_v), q]
            * self.single_train_throughput_limit[q]
            * self.ramp_down_limit[q]
            * d
        ) <= 0


def upper_ramping_limit(  # SWITCHED OFF (replaced by gx_ramp_up_limit). How fast output may rise:
    self, s, t, d, s_0, t_0, d_0, s_v, t_v, d_v, s_v0, t_v0, d_v0, q
):
    if floor(self.time_values[t] / self.vector_operating_duration) == 0:  # first hour: no limit
        return Constraint.Skip
    elif self.relaxed_ramping:  # relaxed ramping (on):
        if self.ramp_up_limit[q] * self.vector_operating_duration * d_v >= 1:  # a train could reach full load within the decision period anyway:
            return Constraint.Skip  # no constraint
        else:  # otherwise:
            return (  # (NH3 now
                self.energy_vector_production_flux[(s_v, t_v, d_v), q]
                - self.energy_vector_production_flux[(s_v0, t_v0, d_v0), q]  # - NH3 an hour earlier) in t/h
            ) / self.vector_calorific_value[q] - (  # must not exceed
                self.capacity_vector_production[q]  # (maximum trains (5)
                + 1  # + 1
                - self.number_active_trains[(s_v, t_v, d_v), q]  # - trains running now): grows with the number of idle trains
            ) * (  # x
                self.single_train_throughput_limit[q]  # 114 t/h
                * self.ramp_up_limit[q]  # x 0.1 per hour
                * self.vector_operating_duration  # x hours per decision
                * d  # x step length
            ) <= 0
    else:  # not relaxed: the same without the decision-period term
        return (
            self.energy_vector_production_flux[(s_v, t_v, d_v), q]
            - self.energy_vector_production_flux[(s_v0, t_v0, d_v0), q]
        ) / self.vector_calorific_value[q] - (
            self.capacity_vector_production[q]
            + 1
            - self.number_active_trains[(s_v, t_v, d_v), q]
        ) * (
            self.single_train_throughput_limit[q]
            * self.ramp_up_limit[q]
            * d
        ) <= 0


def origin_vector_storage_balance(  # SWITCHED OFF (replaced by GeoStoch-X's NH3 tank). h2_plan's NH3 tank balance:
    self, s, t, d, s_0, t_0, d_0, s_v, t_v, d_v, s_v0, t_v0, d_v0, q
):
    return (
        (self.vector_storage_origin[s, t, d, q] - self.vector_storage_origin[s_0, t_0, d_0, q])  # (level now - level an hour earlier) in kt ...
        * 1000  # ... x 1000 = tonnes
        + (  # + (
            -self.energy_vector_production_flux[(s_v, t_v, d_v), q]  # - NH3 made in t/h (GJ/h x 0.95 kept / 18.8)
            * self.vector_fugitive_efficiency[q]
            / self.vector_calorific_value[q]
            + self.number_ships_charging[s, t, d, q]  # + ships loading x (130,000 t / 8 h loading time)
            * (self.ship_storage_capacity[q] / self.loading_time)
        )  # )
        * d  # x 1 hour
        == 0  # = 0
    )


def origin_vector_storage_balance_contiguity(self, s, q):  # SWITCHED OFF. Tank level at the start <= level at the end of each path
    return (
        self.vector_storage_origin[(0, 0, 1), q]
        - self.vector_storage_origin[(s, self.end_time_index.value, 1), q]
        <= 0
    )


def origin_vector_storage_limit(self, s, t, d, q):  # SWITCHED OFF. Tank level <= tank size
    return self.vector_storage_origin[s, t, d, q] - self.capacity_vector_storage_origin[q] <= 0


def origin_storage_min(self, s, t, d, q):  # SWITCHED OFF. Tank level >= 0 (the 0 x size form allows a minimum fraction)
    return 0 * self.capacity_vector_storage_origin[q] - self.vector_storage_origin[s, t, d, q] <= 0


def shipping_balance_charging_t_0(self, q):  # SWITCHED OFF. Ships loading in the first hour = ships that start loading then
    return self.number_ships_charging[0, 0, 1, q] == self.number_ships_start_charging[(0, 0, 1), q]


def shipping_balance_charging(  # SWITCHED OFF. Number of ships loading over time:
    self, s, t, d, s_0, t_0, d_0, s_c, t_c, d_c, s_c0, t_c0, d_c0, s_cd, t_cd, d_cd, q
):
    if t == t_c:  # at a ship decision hour:
        return (  # ships loading now
            self.number_ships_charging[s, t, d, q]
            == self.number_ships_charging[s_0, t_0, d_0, q]  # = ships loading an hour earlier
            + self.number_ships_start_charging[(s_c, t_c, d_c), q] * d  # + ships starting now
        )
    if (t - self.loading_time) == t_cd:  # when a loading started 8 h ago ends:
        return (  # ships loading now
            self.number_ships_charging[s, t, d, q]
            == self.number_ships_charging[s_0, t_0, d_0, q]  # = ships loading an hour earlier
            - self.number_ships_start_charging[(s_cd, t_cd, d_cd), q] * d  # - ships that started 8 h ago
        )
    else:  # any other hour:
        return self.number_ships_charging[s, t, d, q] == self.number_ships_charging[s_0, t_0, d_0, q]  # unchanged


def total_capital_expenditure(self):  # SWITCHED OFF. h2_plan's capital cost (its own cost data), summed into CAPEX:
    expr = 0  # start from zero
    if self.wind:  # wind on:
        expr += self.turbine_unit_capital_cost * self.capacity_number_turbines * self.amortisation_turbine  # + turbine cost x turbines x replacement factor
    if self.solar:  # solar on:
        expr += self.solar_unit_capital_cost * self.capacity_solar * self.amortisation_solar  # + solar cost x MW x replacement factor
    expr += self.fuel_cell_unit_capital_cost * self.capacity_HFC * self.amortisation_fuel_cell  # + fuel cell cost x size x replacement factor
    expr += sum(  # + electrolyser cost x size x replacement factor
        self.electrolyser_unit_capital_cost[k]
        * self.capacity_electrolysers[k]
        * self.amortisation_electrolysers[k]
        for k in self.electrolysers
    )
    expr += (  # + compressor cost x throughput x replacement factor
        self.compressor_throughput
        * self.compressor_unit_capital_cost
        * self.amortisation_compressor
    )
    expr += (  # + H2 storage cost (per t, so / 120 to per GJ) x size x factor x scale factor
        self.hydrogen_storage_unit_capital_cost
        / self.hydrogen_LHV
        * self.capacity_gH2_storage
        * self.amortisation_hydrogen_storage
        * self.hydrogen_storage_cost_sf
    )
    expr += sum(  # + NH3 train cost x the fixed maximum number of trains (5) x factor
        self.vector_production_unit_capital_cost[q]
        * self.capacity_vector_production[q]
        * self.amortisation_vector_production[q]
        for q in self.vectors
    )
    expr += sum(  # + NH3 tank cost x tank size x factor
        self.capacity_vector_storage_origin[q]
        * self.vector_storage_unit_capital_cost[q]
        * self.amortisation_vector_storage[q]
        for q in self.vectors
    )
    return expr - self.CAPEX <= 0  # total <= CAPEX


def total_operating_expenditure(self, s):  # SWITCHED OFF. h2_plan's operating cost for scenario s, summed into OPEX[s]:
    expr = 0  # start from zero
    if self.wind:  # wind on:
        expr += self.turbine_unit_operating_cost * self.capacity_number_turbines * self.amortisation_plant  # + turbine O&M x turbines x annuity factor
    if self.solar:  # solar on:
        expr += self.solar_unit_operating_cost * self.capacity_solar * self.amortisation_plant  # + solar O&M
    expr += self.fuel_cell_unit_operating_cost * self.capacity_HFC * self.amortisation_plant  # + fuel cell O&M
    if self.grid_connection.value:  # grid connected (not here):
        expr += (  # + net grid use x grid price factor x mean power cost x annuity x scale to a year
            self.net_grid[s]
            * self.grid_energy_factor
            * self.LCAP
            * self.amortisation_plant
            * (8760 / horizon_hours(self))
        )
    expr += sum(  # + electrolyser O&M
        self.electrolyser_unit_operating_cost[k]
        * self.capacity_electrolysers[k]
        * self.amortisation_plant
        for k in self.electrolysers
    )
    expr += (  # + compressor O&M
        self.compressor_throughput
        * self.compressor_unit_operating_cost
        * self.amortisation_plant
    )
    expr += (  # + H2 storage O&M
        self.hydrogen_storage_unit_operating_cost
        / self.hydrogen_LHV
        * self.capacity_gH2_storage
        * self.amortisation_plant
        * self.hydrogen_storage_cost_sf
    )
    expr += sum(  # + NH3 train O&M (fixed maximum trains)
        self.vector_production_unit_operating_cost[q]
        * self.capacity_vector_production[q]
        * self.amortisation_plant
        for q in self.vectors
    )
    expr += sum(  # + NH3 tank O&M
        self.capacity_vector_storage_origin[q]
        * self.vector_storage_unit_operating_cost[q]
        for q in self.vectors
    ) * self.amortisation_plant
    return expr - self.OPEX[s] <= 0  # total <= OPEX of this scenario

def generate_inequalities(model):  # build every constraint above on the model (called by H2Planning.setup_model)
    # (each line below creates one constraint per index of the set given)
    # Energy balance for the energy production of the system
    model.energy_balance = Constraint(model.vector_set_time, rule=energy_balance)  # SWITCHED OFF: electricity balance, one per hour
    model.grid_use_balance = Constraint(model.scenario, rule=grid_use_balance)  # ACTIVE: net grid use per scenario
    model.grid_use_limit = Constraint(model.scenario, rule=grid_use_limit)  # ACTIVE: grid limit per scenario

    # Electrolysis equations
    model.electrolyser_production = Constraint(  # ACTIVE: electrolysis, one per operating point
        model.full_set, rule=electrolyser_production
    )
    model.electrolyser_capacity = Constraint(  # ACTIVE: electrolyser capacity, per point and type
        model.full_set, model.electrolysers, rule=electrolyser_capacity
    )

    # Gaseous hydrogen storage equations
    model.hydrogen_storage_balance = Constraint(  # SWITCHED OFF: H2 buffer balance, one per hour on every path
        model.continuity_set, rule=hydrogen_storage_balance
    )
    model.hydrogen_storage_balance_contiguity = Constraint(  # SWITCHED OFF: buffer start = end, per scenario
        model.scenario, rule=hydrogen_storage_balance_contiguity
    )
    model.hydrogen_storage_limit = Constraint(  # ACTIVE: buffer level <= size, per point
        model.full_set, rule=hydrogen_storage_limit
    )
    model.hydrogen_storage_lower_limit = Constraint(  # ACTIVE: buffer level >= 20 % of size, per point
        model.full_set, rule=hydrogen_storage_lower_limit
    )
    model.influent_hydrogen_balance = Constraint(  # ACTIVE: compressor outlet split, per point
        model.full_set, rule=influent_hydrogen_balance
    )
    model.effluent_hydrogen_balance = Constraint(  # ACTIVE: hydrogen for the NH3 trains, per hour
        model.vector_set_time, model.vectors, rule=effluent_hydrogen_balance
    )

    # Compression equations
    model.compression_limit = Constraint(  # ACTIVE: compressor power <= rating, per point
        model.full_set, rule=compression_limit
    )
    model.compression_balance = Constraint(  # ACTIVE: compressor electricity, per point
        model.full_set, rule=compressor_balance
    )
    model.compressor_throughput_limit = Constraint(  # ACTIVE: compressor size in t H2/h, per point
        model.full_set, rule=compressor_throughput_limit
    )

    # Vector production equations
    model.vector_production_energy_balance = Constraint(  # ACTIVE: NH3 train electricity, per hour
        model.vector_set_time, model.vectors, rule=vector_production_energy_balance
    )
    model.vector_upper_production_limit = Constraint(  # ACTIVE: NH3 made <= running trains x 114 t/h
        model.vector_set_time, model.vectors, rule=vector_upper_production_limit
    )
    model.vector_lower_production_limit = Constraint(  # ACTIVE: NH3 made >= running trains x 40 % x 114 t/h
        model.vector_set_time, model.vectors, rule=vector_lower_production_limit
    )
    model.active_train_limit = Constraint(  # SWITCHED OFF: running trains <= fixed maximum
        model.vector_set_time, model.vectors, rule=active_train_limit
    )
    model.lower_ramping_limit = Constraint(  # SWITCHED OFF: ramp-down limit, per hour
        model.vector_continuity_set, model.vectors, rule=lower_ramping_limit
    )
    model.upper_ramping_limit = Constraint(  # SWITCHED OFF: ramp-up limit, per hour
        model.vector_continuity_set, model.vectors, rule=upper_ramping_limit
    )

    # Vector storage equations
    model.origin_vector_storage_balance = Constraint(  # SWITCHED OFF: h2_plan's NH3 tank balance
        model.vector_continuity_set, model.vectors, rule=origin_vector_storage_balance
    )
    model.origin_vector_storage_balance_contiguity = Constraint(  # SWITCHED OFF: tank start <= end
        model.scenario, model.vectors, rule=origin_vector_storage_balance_contiguity
    )
    model.origin_vector_storage_limit = Constraint(  # SWITCHED OFF: tank level <= size
        model.full_set, model.vectors, rule=origin_vector_storage_limit
    )
    model.origin_vector_storage_lower_limit = Constraint(  # SWITCHED OFF: tank level >= minimum
        model.full_set, model.vectors, rule=origin_storage_min
    )
    model.shipping_balance_charging = Constraint(  # SWITCHED OFF: ships loading over time
        model.shipping_continuity_set, model.vectors, rule=shipping_balance_charging
    )
    model.shipping_balance_charging_t_0 = Constraint(  # SWITCHED OFF: ships in the first hour
        model.vectors, rule=shipping_balance_charging_t_0
    )

    # Fuel cell equations
    model.fuel_cell_production_curve = Constraint(  # ACTIVE: fuel cell efficiency, per point
        model.full_set, rule=fuel_cell_production_curve
    )
    model.fuel_cell_capacity = Constraint(  # ACTIVE: fuel cell capacity, per point
        model.full_set, rule=fuel_cell_capacity
    )

    # Cost equations
    model.total_capital_expenditure = Constraint(  # SWITCHED OFF: h2_plan capital cost
        rule=total_capital_expenditure
    )
    model.total_operating_expenditure = Constraint(  # SWITCHED OFF: h2_plan operating cost, per scenario
        model.scenario, rule=total_operating_expenditure
    )
    model.obj_constraint_2 = Constraint(rule=obj_constraint_2)  # SWITCHED OFF: h2_plan annual output

    if model.net_present_value.value:  # NPV switch on (it is):
        model.NPV = Constraint(rule=NPV)  # SWITCHED OFF: NPV objective constraint
    else:  # otherwise:
        model.obj_constraint = Constraint(rule=obj_constraint)  # (levelised-cost constraint, not built here)

    if model.grid_wheel:  # wheeling on (not here):
        model.grid_wheel_lim = Constraint(  # wheeling limit
            model.continuity_set, rule=grid_wheel_lim
        )