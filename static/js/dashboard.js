
(function () {
    "use strict";

    const MAX_POINTS = 30;
    const labels = [];
    const temperatureData = [];
    const humidityData = [];

    const temperatureElement = document.getElementById("temperature");
    const humidityElement = document.getElementById("humidity");
    const distanceElement = document.getElementById("distance");
    const knobElement = document.getElementById("knob");
    const knobPressedElement = document.getElementById("knob-pressed");
    const buttonsElement = document.getElementById("buttons");
    const movementElement = document.getElementById("movement");
    const statusElement = document.getElementById("mqtt-status");
    const updateElement = document.getElementById("last-update");

    const ctx = document.getElementById("sensor-chart");

    const chart = new Chart(ctx, {
        type: "line",
        data: {
            labels: labels,
            datasets: [
                {
                    label: "Temperature",
                    data: temperatureData,
                    borderColor: "#38bdf8",
                    backgroundColor: "rgba(56,189,248,0.12)",
                    tension: 0.3
                },
                {
                    label: "Humidity",
                    data: humidityData,
                    borderColor: "#a78bfa",
                    backgroundColor: "rgba(167,139,250,0.12)",
                    tension: 0.3
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            scales: {
                x: {
                    ticks: { color: "#94a3b8" },
                    grid: { color: "#334155" }
                },
                y: {
                    ticks: { color: "#94a3b8" },
                    grid: { color: "#334155" }
                }
            },
            plugins: {
                legend: {
                    labels: { color: "#f8fafc" }
                }
            }
        }
    });

    function formatValue(value) {
        return typeof value === "number"
            ? value.toFixed(2)
            : String(value);
    }

    function displayValue(element, value) {
        element.textContent =
            value === undefined || value === null
                ? "--"
                : formatValue(value);
    }

    function updateChart(thermo) {
        if (!thermo || typeof thermo.temperature !== "number") {
            return;
        }

        const now = new Date().toLocaleTimeString();

        labels.push(now);
        temperatureData.push(thermo.temperature);

        humidityData.push(
            typeof thermo.humidity === "number"
                ? thermo.humidity
                : null
        );

        while (labels.length > MAX_POINTS) {
            labels.shift();
            temperatureData.shift();
            humidityData.shift();
        }

        chart.update("none");
    }

    function updateDashboard(snapshot) {
        if (!snapshot || !snapshot.sensors) return;

        const sensors = snapshot.sensors;
        const mqtt = snapshot.mqtt || {};

        statusElement.textContent = mqtt.connected
            ? "MQTT: Connected"
            : "MQTT: Disconnected";

        statusElement.classList.toggle("online", !!mqtt.connected);
        statusElement.classList.toggle("offline", !mqtt.connected);

        const thermo = sensors["arduino/thermo"]?.data;
        const distance = sensors["arduino/distance"]?.data;
        const knob = sensors["arduino/knob"]?.data;
        const movement = sensors["arduino/movement"]?.data;
        const buttons = sensors["arduino/buttons"]?.data;

        displayValue(
            temperatureElement,
            thermo?.temperature
        );

        displayValue(
            humidityElement,
            thermo?.humidity
        );

        if (distance && typeof distance === "object") {
            distanceElement.textContent = Object.entries(distance)
                .map(([key, value]) => `${key}: ${formatValue(value)}`)
                .join(" | ");
        } else {
            distanceElement.textContent = "--";
        }

        displayValue(knobElement, knob?.value);

        knobPressedElement.textContent =
            knob?.pressed === undefined
                ? "No data"
                : `Pressed: ${knob.pressed ? "Yes" : "No"}`;

        buttonsElement.textContent = buttons
            ? JSON.stringify(buttons, null, 2)
            : "No button data";

        movementElement.textContent = movement
            ? JSON.stringify(movement, null, 2)
            : "No movement data";

        updateElement.textContent =
            " | Last update: " + new Date().toLocaleTimeString();

        if (thermo) updateChart(thermo);
    }

    if (typeof io !== "undefined") {
        const socket = io();

        socket.on("connect", () => {
            console.log("Dashboard connected to Socket.IO");
        });

        socket.on("sensor_update", updateDashboard);

        socket.on("disconnect", () => {
            console.warn("Socket.IO disconnected");
        });
    }

    async function loadInitialData() {
        try {
            const response = await fetch("/api/sensors");

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            updateDashboard(await response.json());
        } catch (error) {
            console.error("Unable to load sensor data:", error);
        }
    }

    loadInitialData();
})();
