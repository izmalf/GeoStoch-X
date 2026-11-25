"""
This module contains the plotting functions for the stochastic model.
"""
# (opt/core.py). Each plot draws one line per leaf scenario across the horizon.
from matplotlib.pyplot import (  # plotting functions
    subplots, show, legend, gca, bar, xticks, fill_between, minorticks_on, tick_params  # (figure, show, legend, axes, bar chart, x ticks, shading, minor ticks, tick style)
)
from matplotlib.ticker import MaxNLocator  # whole-number axis ticks
from numpy import array, zeros, size, floor, max  # arrays and maths
from pyomo.environ import value  # read numbers from the model


def wind_energy(self):  # plot: wind + solar power over time
    """
    Plot the energy produced by wind and solar turbines over time.
    """
    # Initialize the subplots environment and employ the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots

    # Initialize a line counter to update the legend entry and color.
    line_counter = 0  # colour counter starts at the first colour

    # Initialize capacity factor dictionary for wind and solar.
    self.cap_factor = {'wind': [], 'solar': []}  # capacity factor of each path (stored on the object)

    # Loop through each scenario to plot energy data.
    for s in self.instance.scenario:  # each leaf scenario (one line per path)
        power_wind = array(len(self.instance.time))  # placeholders (replaced below)
        power_solar = array(len(self.instance.time))

        # Calculate wind energy if wind turbines are present.
        if self.instance.wind:  # wind on:
            power_wind = array([  # wind power per hour on path s:
                self.instance.turbine_power[(st)] for st in self.instance.full_set  # GJ/h per turbine at each point ...
                for _ in range(st[2]) if st[0] == s  # repeated for each hour of the step, only for path s
            ]) * int(self.instance.capacity_number_turbines.value)  # ... x number of turbines (rounded down)
            time = array([  # the (hour, step length) of every point on path s:
                (st[1], st[2]) for st in self.instance.full_set  # hour and step length of each operating point
                for _ in range(st[2]) if st[0] == s  # repeated for each hour of the step, only for path s
            ])
            self.cap_factor['wind'].append(  # capacity factor of this path:
                sum(power_wind) / (max(power_wind) * len(power_wind))  # mean output / peak output
            )

        # Calculate solar energy if solar panels are present.
        if self.instance.solar:  # solar on:
            power_solar = array([  # solar power per hour on path s:
                0.0036 * self.instance.solar_power[(st)] for st in self.instance.full_set  # kW per MW x 0.0036 = GJ/h per MW ...
                for _ in range(st[2]) if st[0] == s  # repeated for each hour of the step, only for path s
            ]) * int(self.instance.capacity_solar.value)  # ... x solar MW (rounded down)
            time = array([  # the (hour, step length) of every point on path s:
                (st[1], st[2]) for st in self.instance.full_set  # hour and step length of each operating point
                for _ in range(st[2]) if st[0] == s  # repeated for each hour of the step, only for path s
            ])
            self.cap_factor['solar'].append(  # capacity factor of this path:
                sum(power_solar) / (max(power_solar) * len(power_solar))  # mean / peak
            )

        # Plot the combined wind and solar energy.
        ax.plot(  # draw the line:
            range(time[0][0], time[-1][0] + time[-1][1]),  # x: hours from the first to the last
            power_wind + power_solar,  # y: wind + solar
            color=cmap[line_counter],  # this line's colour
            linewidth=self.linewidth  # line width set in generate_plots
        )

        # Update the line counter.
        line_counter += 1  # next colour for the next line
        if line_counter >= len(cmap):  # past the last colour:
            line_counter = 0  # colour counter starts at the first colour

    # Update the axes labels and title.
    ax.set(  # axis labels and title:
        xlabel='Time [h]',  # x-axis label
        ylabel='Energy [GJ/h]',  # y-axis label
        title='Renewable Energy against Time'  # plot title
    )
    ax.set_ylim(bottom=0)  # y-axis starts at 0

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot


def grid_energy(self):  # plot: grid power over time (zero for GeoStoch-X)
    """
    Plot the energy supplied by the grid over time.
    """
    # Initialize the subplots environment and employ the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots

    # Initialize a line counter to update the legend entry and color.
    line_counter = 0  # colour counter starts at the first colour

    # Loop through each scenario to plot grid energy data.
    for s in self.instance.scenario:  # each leaf scenario (one line per path)
        time = [  # the (hour, step length) of every point on path s:
            (st[1], st[2]) for st in self.instance.full_set  # hour and step length of each operating point
            for _ in range(st[2]) if st[0] == s  # repeated for each hour of the step, only for path s
        ]
        ax.plot(  # draw the line:
            range(time[0][0], time[-1][0] + time[-1][1]),  # x: hours from the first to the last
            array([self.instance.energy_grid[(s, t)].value for t in time]),  # y: grid power each hour
            color=cmap[line_counter],  # this line's colour
            linewidth=self.linewidth  # line width set in generate_plots
        )

        # Update the line counter.
        line_counter += 1  # next colour for the next line
        if line_counter >= len(cmap):  # past the last colour:
            line_counter = 0  # colour counter starts at the first colour

    # Update the axes labels and title.
    ax.set(  # axis labels and title:
        xlabel='Time [h]',  # x-axis label
        ylabel='Energy [GJ/h]',  # y-axis label
        title='Grid Energy against Time'  # plot title
    )
    ax.set_ylim(bottom=0)  # y-axis starts at 0

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot


def curtailed_energy(self):  # plot: curtailed power over time
    """
    Plot the curtailed energy over time.
    """
    # Initialize the subplots environment and employ the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots

    # Initialize a line counter to update the legend entry and color.
    line_counter = 0  # colour counter starts at the first colour

    # Loop through each scenario to plot curtailed energy data.
    for s in self.instance.scenario:  # each leaf scenario (one line per path)
        time = [  # the (hour, step length) of every point on path s:
            (st[1], st[2]) for st in self.instance.full_set  # hour and step length of each operating point
            for _ in range(st[2]) if st[0] == s  # repeated for each hour of the step, only for path s
        ]
        if self.instance.grid_wheel:  # wheeling on:
            y = array([  # y = curtailed + wheeled power
                self.instance.energy_curtailed[(s, t)].value +
                self.instance.energy_wheeled[(s, t)].value for t in time
            ])
        else:  # otherwise:
            y = array([  # y = curtailed power
                self.instance.energy_curtailed[(s, t)].value for t in time
            ])
        ax.plot(  # draw the line:
            range(time[0][0], time[-1][0] + time[-1][1]),  # x: hours from the first to the last
            y,  # y: the values; y: the values
            color=cmap[line_counter],  # this line's colour
            linewidth=self.linewidth  # line width set in generate_plots
        )

        # Update the line counter.
        line_counter += 1  # next colour for the next line
        if line_counter >= len(cmap):  # past the last colour:
            line_counter = 0  # colour counter starts at the first colour

    # Update the axes labels and title.
    ax.set(  # axis labels and title:
        xlabel='Time [h]',  # x-axis label
        ylabel='Energy [GJ/h]',  # y-axis label
        title='Curtailed Energy against Time'  # plot title
    )

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot


def hydrogen_storage_tank_level(self):  # plot: H2 buffer level over time
    """
    Plot the hydrogen storage tank level over time.
    """
    # Initialize the subplots environment and employ the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots

    # Initialize a line counter to update the legend entry and color.
    line_counter = 0  # colour counter starts at the first colour

    # Loop through each scenario to plot hydrogen storage data.
    for s in self.instance.scenario:  # each leaf scenario (one line per path)
        time = [  # the (hour, step length) of every point on path s:
            (st[1], st[2]) for st in self.instance.full_set  # hour and step length of each operating point
            for _ in range(st[2]) if st[0] == s  # repeated for each hour of the step, only for path s
        ]
        ax.plot(  # draw the line:
            range(time[0][0], time[-1][0] + time[-1][1]),  # x: hours from the first to the last
            array([self.instance.gh2_storage[(s, t)].value for t in time]),  # y: buffer level (GJ) each hour
            color=cmap[line_counter],  # this line's colour
            linewidth=self.linewidth  # line width set in generate_plots
        )

        # Update the line counter.
        line_counter += 1  # next colour for the next line
        if line_counter >= len(cmap):  # past the last colour:
            line_counter = 0  # colour counter starts at the first colour

    # Update the axes labels and title.
    ax.set(  # axis labels and title:
        xlabel='Time [h]',  # x-axis label
        ylabel='Hydrogen Storage at Origin [GJ]',  # y-axis label
        title='Hydrogen Storage Against Time'  # plot title
    )
    ax.set_ylim(bottom=0)  # y-axis starts at 0

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot

def origin_storage_tank_levels(self):  # plot: NH3 tank level over time (h2_plan's tank)
    """
    Plots the storage levels of vectors at the origin over time.
    """
    # Initialize the subplots environment and apply the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots

    # Line counter to cycle through colors.
    line_counter = 0  # colour counter starts at the first colour

    for s in self.instance.scenario:  # each leaf scenario (one line per path)
        # Extract time intervals for the current scenario.
        time = [(st[1], st[2]) for st in self.instance.full_set for _ in range(st[2]) if st[0] == s]  # (hour, step length) of every point on path s
        for i in self.instance.vectors:  # each carrier
            # Plot the storage levels for each vector.
            ax.plot(  # draw the line:
                range(time[0][0], time[-1][0] + time[-1][1]),  # x: hours from the first to the last
                array([self.instance.vector_storage_origin[(s, t[0], t[1]), i].value for t in time]),  # y: tank level each hour
                label=i,  # legend label (electrolyser type or carrier)
                color=cmap[line_counter],  # this line's colour
                linewidth=self.linewidth  # line width set in generate_plots
            )
        line_counter += 1  # next colour for the next line
        if line_counter >= len(cmap):  # past the last colour:
            line_counter = 0  # colour counter starts at the first colour

    # Update the axes.
    ax.set(  # axis labels and title:
        xlabel='Time [h]',  # x-axis label
        ylabel='Vector Storage at Origin [TJ]',  # y-axis label
        title='Origin Vector Storage Against Time'  # plot title
    )
    ax.set_ylim(bottom=0)  # y-axis starts at 0

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot


def hydrogen_production(self):  # plot: hydrogen production (electrolyser power) over time
    """
    Plots the hydrogen production over time.
    """
    # Initialize the subplots environment and apply the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots

    # Line counter to cycle through colors.
    line_counter = 0  # colour counter starts at the first colour

    for s in self.instance.scenario:  # each leaf scenario (one line per path)
        # Extract time intervals for the current scenario.
        time = [(st[1], st[2]) for st in self.instance.full_set for _ in range(st[2]) if st[0] == s]  # (hour, step length) of every point on path s
        y = zeros(int(size(time) / 2))  # running total, one value per hour

        for i in self.instance.electrolysers:  # each electrolyser type
            # Update the y array for stacked plotting.
            y += array([self.instance.energy_electrolysers[(s, t[0], t[1]), i].value for t in time])  # add its power each hour

            # Plot the hydrogen production.
            ax.plot(  # draw the line:
                range(time[0][0], time[-1][0] + time[-1][1]),  # x: hours from the first to the last
                y,  # y: the values
                label=i,  # legend label (electrolyser type or carrier)
                color=cmap[line_counter],  # this line's colour
                linewidth=self.linewidth  # line width set in generate_plots
            )

        line_counter += 1  # next colour for the next line
        if line_counter >= len(cmap):  # past the last colour:
            line_counter = 0  # colour counter starts at the first colour

    # Update the axes.
    ax.set(  # axis labels and title:
        xlabel='Time [h]',  # x-axis label
        ylabel='Hydrogen Production [GJ/h]',  # y-axis label
        title='Hydrogen Production Against Time'  # plot title
    )
    ax.set_ylim(bottom=0)  # y-axis starts at 0

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot


def vector_production(self):  # plot: NH3 production over time
    """
    Plots the production of vectors over time.
    """
    # Initialize the subplots environment and apply the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots

    # Line counter to cycle through colors.
    line_counter = 0  # colour counter starts at the first colour

    for s in self.instance.scenario:  # each leaf scenario (one line per path)
        # Extract time intervals for the current scenario.
        time = [(st[1], st[4], st[5]) for st in self.instance.vector_set_time for _ in range(st[2]) if st[3] == s]  # (hour, node, step) of each hour on path s, with its train decision
        y = zeros(int(size(time) / 3))  # running total, one value per hour

        for i in self.instance.vectors:  # each carrier
            # Update the y array for stacked plotting.
            y += array([self.instance.energy_vector_production_flux[(s, t[1], t[2]), i].value for t in time])  # add its production each hour (GJ/h)

            # Plot the vector production.
            ax.plot(  # draw the line:
                [t[0] for t in time],  # x: the hours
                y,  # y: the values
                label=i,  # legend label (electrolyser type or carrier)
                color=cmap[line_counter],  # this line's colour
                linewidth=self.linewidth  # line width set in generate_plots
            )

        line_counter += 1  # next colour for the next line
        if line_counter >= len(cmap):  # past the last colour:
            line_counter = 0  # colour counter starts at the first colour

    # Update the axes.
    ax.set(  # axis labels and title:
        xlabel='Time [h]',  # x-axis label
        ylabel='Vector Production [GJ/h]',  # y-axis label
        title='Vector Production Against Time'  # plot title
    )

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot


def active_trains(self):  # plot: number of running trains over time
    """
    Plots the number of active trains over time.
    """
    # Initialize the subplots environment and apply the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots

    # Line counter to cycle through colors.
    line_counter = 0  # colour counter starts at the first colour

    for s in self.instance.scenario:  # each leaf scenario (one line per path)
        # Extract time intervals for the current scenario.
        time = [(st[1], st[4], st[5]) for st in self.instance.vector_set_time for _ in range(st[2]) if st[3] == s]  # (hour, node, step) of each hour on path s
        y = zeros(int(size(time) / 3))  # running total

        for i in self.instance.vectors:  # each carrier
            # Update the y array for stacked plotting.
            y += array([self.instance.number_active_trains[(s, t[1], t[2]), i].value for t in time])  # add its running trains each hour

            # Plot the number of active trains.
            ax.plot(  # draw the line:
                [t[0] for t in time],  # x: the hours
                y,  # y: the values
                label=i,  # legend label (electrolyser type or carrier)
                color=cmap[line_counter],  # this line's colour
                linewidth=self.linewidth  # line width set in generate_plots
            )

        line_counter += 1  # next colour for the next line
        if line_counter >= len(cmap):  # past the last colour:
            line_counter = 0  # colour counter starts at the first colour

    # Update the axes.
    ax.set(  # axis labels and title:
        xlabel='Time [h]',  # x-axis label
        ylabel='Number Active Trains',  # y-axis label
        title='Number Active Trains Against Time'  # plot title
    )
    ax.set_ylim(bottom=0)  # y-axis starts at 0

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot


def objective_cdf(self):  # plot: histogram of the LCOH of each scenario path
    """
    Plots the cumulative distribution function (CDF) of the objective values.
    """
    # Initialize the subplots environment and apply the custom color scheme.
    fig, ax = subplots()  # new figure and axes
    cmap = self.custom_cmap  # the colour list set in generate_plots
    y = []  # one LCOH per path

    m = self.instance  # the model
    hours = value(m.end_time_index) + 1  # hours per path
    stages, branches = value(m.n_stages), value(m.n_stochastics)  # number of stages and branches
    for scenario in m.scenario:  # each leaf scenario (path)
        # Output along this scenario's path only: at stage k the path passes
        # through node scenario // branches ** (stages - k).
        def on_path(node, t):  # is a node at hour t on this path?
            stage = t // value(m.stage_duration)  # stage of hour t
            return node == scenario // branches ** (stages - stage)  # the path's ancestor at that stage = leaf // branches^(stages - stage)
        discounted_demand = (  # discounted output of this path:
            (8760 / hours) *  # scale to a year
            value(m.amortisation_plant) *  # x annuity factor
            sum(  # summed over carriers:
                sum(  # summed over the hours on this path:
                    m.energy_vector_production_flux[(s_v, t_v, d_v), q].value * d  # NH3 made (GJ/h) x 1 h
                    for s, t, d, s_v, t_v, d_v in m.vector_set_time if on_path(s, t)  # only nodes on this path
                ) / value(m.hydrogen_LHV)  # / 120 GJ/t
                for q in m.vectors
            )
        )
        y.append(1000 * (m.CAPEX.value + m.OPEX[scenario].value) / discounted_demand)  # LCOH of the path = 1000 x (CAPEX + its OPEX) / its output

    # Plot the histogram of objective values.
    ax.hist(y, bins=7, alpha=0.7, color=cmap[0], edgecolor='black')  # histogram, 7 bins

    # Update the axes.
    ax.set(  # axis labels and title:
        xlabel='LCOH of each scenario path [$/kg H2-eq]',  # x-axis label
        ylabel='Number of scenarios',  # y-axis label
        title='Objective value by scenario'  # plot title
    )

    # Update plot settings.
    gca().yaxis.set_major_locator(MaxNLocator(integer=True))  # whole-number y-axis ticks
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers.
    tick_params(  # minor-tick style:
        which='minor',  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction='out',  # pointing outwards
        labelsize=0  # no labels
    )

    # Display the plot.
    show()  # display the plot

def LCOH_contributions(self, threshold):  # plot: stacked bar of LCOH by component (CAPEX and O&M)
    """
    Plot the Levelized Cost of Hydrogen (LCOH) contributions as a bar chart.

    Args:
        threshold (float): Minimum contribution value to include in the chart.
    """
    # Calculate discounted demand
    self.instance.discounted_demand = (  # discounted annual output (same formula as obj_constraint_2 in ineq.py):
        (8760 / (value(self.instance.end_time_index) + 1))  # scale to a year
        * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
        * sum(  # x summed over carriers:
            sum(  # summed over every node and hour:
                (self.instance.leaf_nodes[s, t, d])  # leaf count of the node
                * self.instance.energy_vector_production_flux[(s_v, t_v, d_v), q].value  # x NH3 made (GJ/h)
                * d  # x 1 h
                for s, t, d, s_v, t_v, d_v in self.instance.vector_set_time  # over every hour
            )
            / value(self.instance.hydrogen_LHV)  # / 120 GJ/t
            for q in self.instance.vectors  # (each carrier)
        )
    ) / len(self.instance.scenario.data())  # / 27 paths: equal-weight average

    # Initialize categories and contributions
    categories = ["Total LCOH"]  # first bar: the total
    OPEX = [  # total O&M per kg:
        (10**3)  # 1000 x (cost units -> per kg)
        * sum(self.instance.OPEX[s].value / len(self.instance.scenario) for s in self.instance.scenario)  # x mean OPEX over the paths
        / self.instance.discounted_demand  # / discounted annual output = cost per kg
    ]
    CAPEX = [(10**3) * self.instance.CAPEX.value / self.instance.discounted_demand]  # total capital cost per kg

    # Add wind turbine contributions
    if self.instance.wind:  # wind on: add a wind bar
        categories.append("Wind Turbines")  # add a bar label
        OPEX.append(  # its O&M per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.turbine_unit_operating_cost  # x O&M per unit
            * self.instance.capacity_number_turbines.value  # x installed size
            * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        CAPEX.append(  # its capital cost per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.turbine_unit_capital_cost  # x capital cost per unit
            * self.instance.capacity_number_turbines.value  # x installed size
            * self.instance.amortisation_turbine  # x replacement factor of this equipment
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )

    # Add solar panel contributions
    if self.instance.solar:  # solar on: add a solar bar
        categories.append("Solar Panels")  # add a bar label
        OPEX.append(  # its O&M per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.solar_unit_operating_cost  # x O&M per unit
            * self.instance.capacity_solar.value  # x installed size
            * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        CAPEX.append(  # its capital cost per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.solar_unit_capital_cost  # x capital cost per unit
            * self.instance.capacity_solar.value  # x installed size
            * self.instance.amortisation_solar  # x replacement factor of this equipment
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )

    # Add grid connection contributions
    if self.instance.grid_connection.value:  # grid connected: add a grid bar
        grid_contribution = (  # grid cost per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * sum(self.instance.net_grid[s].value / len(self.instance.scenario) for s in self.instance.scenario)  # x mean net grid use
            * self.instance.LCAP  # x mean power cost
            * self.instance.grid_energy_factor.value  # x grid price factor
            * (8760 / (value(self.instance.end_time_index) + 1))  # x scale to a year
            * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        if grid_contribution >= threshold:  # only show items above the threshold (0.01 per kg)
            categories.append("Grid Connection")  # add a bar label
            OPEX.append(grid_contribution)  # grid is all O&M
            CAPEX.append(0)  # no capital cost

    # Add fuel cell contributions
    fuel_cell_contribution = (  # fuel cell capital cost per kg:
        (10**3)  # 1000 x (cost units -> per kg)
        * self.instance.fuel_cell_unit_capital_cost  # x capital cost per unit
        * self.instance.capacity_HFC.value  # x installed size
        * self.instance.amortisation_fuel_cell  # x replacement factor of this equipment
        / self.instance.discounted_demand  # / discounted annual output = cost per kg
    )
    if fuel_cell_contribution >= threshold:  # only show items above the threshold (0.01 per kg)
        categories.append("Fuel Cell")  # add a bar label
        OPEX.append(  # its O&M per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.fuel_cell_unit_operating_cost  # x O&M per unit
            * self.instance.capacity_HFC.value  # x installed size
            * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        CAPEX.append(fuel_cell_contribution)  # its capital cost per kg

    # Add electrolyser contributions
    for i in self.instance.electrolysers:  # each electrolyser type:
        electrolyser_contribution = (  # its capital cost per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.electrolyser_unit_capital_cost[i]  # x capital cost per unit
            * self.instance.capacity_electrolysers[i].value  # x installed size
            * self.instance.amortisation_electrolysers[i]  # x replacement factor of this equipment
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        if electrolyser_contribution >= threshold:  # only show items above the threshold (0.01 per kg)
            categories.append(f"{i} Electrolysis")  # add a bar label
            OPEX.append(  # its O&M per kg:
                (10**3)  # 1000 x (cost units -> per kg)
                * self.instance.electrolyser_unit_operating_cost[i]  # x O&M per unit
                * self.instance.capacity_electrolysers[i].value  # x installed size
                * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
                / self.instance.discounted_demand  # / discounted annual output = cost per kg
            )
            CAPEX.append(electrolyser_contribution)  # its capital cost per kg

    # Add compressor contributions (sized by hydrogen throughput, t/h)
    compressor_contribution = (  # compressor capital cost per kg:
        (10**3)  # 1000 x (cost units -> per kg)
        * self.instance.compressor_unit_capital_cost  # x capital cost per unit
        * self.instance.compressor_throughput.value  # x installed size
        * self.instance.amortisation_compressor  # x replacement factor of this equipment
        / self.instance.discounted_demand  # / discounted annual output = cost per kg
    )
    if compressor_contribution >= threshold:  # only show items above the threshold (0.01 per kg)
        categories.append("Compressor")  # add a bar label
        OPEX.append(  # its O&M per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.compressor_unit_operating_cost  # x O&M per unit
            * self.instance.compressor_throughput.value  # x installed size
            * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        CAPEX.append(compressor_contribution)  # its capital cost per kg

    # Add gaseous hydrogen storage contributions
    gh2_storage_contribution = (  # H2 storage capital cost per kg:
        (10**3)  # 1000 x (cost units -> per kg)
        * (self.instance.hydrogen_storage_unit_capital_cost / self.instance.hydrogen_LHV)  # x capital cost per unit
        * self.instance.capacity_gH2_storage.value  # x installed size
        * self.instance.amortisation_hydrogen_storage  # x replacement factor of this equipment
        / self.instance.discounted_demand  # / discounted annual output = cost per kg
    )
    if gh2_storage_contribution >= threshold:  # only show items above the threshold (0.01 per kg)
        categories.append("GH2 Storage")  # add a bar label
        OPEX.append(  # its O&M per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * (self.instance.hydrogen_storage_unit_operating_cost / self.instance.hydrogen_LHV)  # x O&M per unit
            * self.instance.capacity_gH2_storage.value  # x installed size
            * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        CAPEX.append(gh2_storage_contribution)  # its capital cost per kg

    # Add vector production contributions
    for i in self.instance.vectors:  # each carrier:
        vector_production_contribution = (  # NH3 train capital cost per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.vector_production_unit_capital_cost[i]  # x capital cost per unit
            * self.instance.capacity_vector_production[i]  # x installed size
            * self.instance.amortisation_vector_production[i]  # x replacement factor of this equipment
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        if vector_production_contribution >= threshold:  # only show items above the threshold (0.01 per kg)
            categories.append(f"{i} Production")  # add a bar label
            OPEX.append(  # its O&M per kg:
                (10**3)  # 1000 x (cost units -> per kg)
                * self.instance.vector_production_unit_operating_cost[i]  # x O&M per unit
                * self.instance.capacity_vector_production[i]  # x installed size
                * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
                / self.instance.discounted_demand  # / discounted annual output = cost per kg
            )
            CAPEX.append(vector_production_contribution)  # its capital cost per kg

    # Add vector storage contributions
    for i in self.instance.vectors:  # each carrier:
        vector_storage_contribution = (  # NH3 tank capital cost per kg:
            (10**3)  # 1000 x (cost units -> per kg)
            * self.instance.capacity_vector_storage_origin[i].value  # x installed size
            * self.instance.vector_storage_unit_capital_cost[i]  # x capital cost per unit
            * self.instance.amortisation_vector_storage[i]  # x replacement factor of this equipment
            / self.instance.discounted_demand  # / discounted annual output = cost per kg
        )
        if vector_storage_contribution >= threshold:  # only show items above the threshold (0.01 per kg)
            categories.append(f"{i} Storage")  # add a bar label
            OPEX.append(  # its O&M per kg:
                (10**3)  # 1000 x (cost units -> per kg)
                * self.instance.capacity_vector_storage_origin[i].value  # x installed size
                * self.instance.vector_storage_unit_operating_cost[i]  # x O&M per unit
                * self.instance.amortisation_plant  # x annuity factor (yearly cost over the life)
                / self.instance.discounted_demand  # / discounted annual output = cost per kg
            )
            CAPEX.append(vector_storage_contribution)  # its capital cost per kg

    # Initialize the subplots environment
    fig, ax = subplots()  # new figure and axes

    # Plot the bar chart
    bar(categories, CAPEX, label="CAPEX", color=self.custom_cmap[0])  # capital-cost bars
    bar(categories, OPEX, bottom=CAPEX, label="OPEX", color=self.custom_cmap[1])  # O&M bars stacked on top

    # Update the axes
    ax.set(ylabel="LCOH [$/kg]")  # y-axis label

    # Update plot settings
    xticks(rotation=45, ha="right")  # slanted x labels
    legend()  # legend
    minorticks_on()  # show minor ticks

    # Update the hyperparameters for the tick markers
    tick_params(  # minor-tick style:
        which="minor",  # minor ticks
        length=2,  # 2 points long
        width=1,  # 1 point wide
        direction="out",  # pointing outwards
        labelsize=0,  # no labels
    )

    # Produce dictionaries of the CAPEX and OPEX breakdowns for the user
    self.CAPEX = dict(zip(categories, CAPEX))  # store the breakdowns on the object
    self.OPEX = dict(zip(categories, OPEX))

    # Display the plot
    show()  # display the plot4^ NOT RUN BY GEOSTOCH-X. Plots of a solved h2_plan model, drawn by H2Planning.generate_plots
    pass  # (does nothing)
