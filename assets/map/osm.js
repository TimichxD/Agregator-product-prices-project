let map;
let bridge;
let points = [];
let markerLayer;

function resizeMap() {
    map.invalidateSize({pan: false});
    paintMarkers();
}

function placePoint(point) {
    return L.marker(point[1], {
        title: point[2],
        icon: L.divIcon({
            className: 'vyg-marker',
            iconSize: [36, 36], iconAnchor: [18, 34],
            html: '<div class="vyg-pin" style="--pin-bg:' + point[4] +
                  ';--pin-fg:' + point[5] + '"><b>' + point[3] + '</b></div>'
        })
    }).on('click', () => bridge.choose(point[0]));
}

function paintMarkers() {
    if (!markerLayer) return;
    markerLayer.clearLayers();
    const cells = new Map();
    const groups = [];
    const visible = map.getBounds().pad(.18);
    const radius = map.getZoom() >= 17 ? 37 : 43;
    for (const point of points) {
        if (!visible.contains(point[1])) continue;
        const pixels = map.project(point[1], map.getZoom());
        const x = Math.floor(pixels.x / radius);
        const y = Math.floor(pixels.y / radius);
        let nearest;
        let distance = radius;
        for (let dx = -1; dx <= 1; dx++) {
            for (let dy = -1; dy <= 1; dy++) {
                for (const group of cells.get((x + dx) + '/' + (y + dy)) || []) {
                    const gap = pixels.distanceTo(group.anchor);
                    if (gap < distance) {
                        nearest = group;
                        distance = gap;
                    }
                }
            }
        }
        if (nearest) {
            nearest.points.push(point);
        } else {
            const group = {anchor: pixels, points: [point]};
            const key = x + '/' + y;
            const cell = cells.get(key) || [];
            cell.push(group);
            cells.set(key, cell);
            groups.push(group);
        }
    }
    for (const {points: cell} of groups) {
        if (cell.length === 1) {
            markerLayer.addLayer(placePoint(cell[0]));
            continue;
        }
        const coordinates = cell.map(p => p[1]);
        const bounds = L.latLngBounds(coordinates);
        const marker = L.marker(cell[0][1], {
            title: cell.length + ' магазинов',
            icon: L.divIcon({
                className: 'vyg-marker',
                iconSize: [38, 38], iconAnchor: [19, 19],
                html: '<div class="vyg-cluster">' + cell.length + '</div>'
            })
        });
        marker.on('click', () => {
            if (map.getZoom() < 18) {
                map.setView(bounds.getCenter(), Math.max(map.getZoom() + 1, map.getBoundsZoom(bounds)));
            } else {
                const menu = document.createElement('div');
                for (const point of cell) {
                    const line = document.createElement('button');
                    line.type = 'button';
                    line.style.display = 'block';
                    line.style.marginBottom = '4px';
                    line.textContent = point[2];
                    line.addEventListener('click', () => bridge.choose(point[0]));
                    menu.appendChild(line);
                }
                marker.bindPopup(menu).openPopup();
            }
        });
        markerLayer.addLayer(marker);
    }
}

function replaceStores(data) {
    points = data;
    resizeMap();
    if (points.length === 1) {
        map.setView(points[0][1], 15);
    } else if (points.length > 1) {
        map.fitBounds(points.map(p => p[1]), {padding: [28, 28], maxZoom: 14});
    } else {
        map.setView([54.750, 55.982], 12);
    }
    paintMarkers();
}

function selectStore(id) {
    const point = points.find(p => p[0] === id);
    if (point) map.setView(point[1], Math.max(16, map.getZoom()));
}

function start(channel) {
    bridge = channel.objects.bridge;
    try {
        map = L.map('map', {zoomControl: false, attributionControl: true, minZoom: 9, maxZoom: 18});
        map.setMaxBounds([[54.25, 55.28], [55.35, 56.71]]);
        L.control.zoom({position: 'bottomright', zoomInTitle: 'Приблизить', zoomOutTitle: 'Отдалить'})
            .addTo(map);
        const warning = document.createElement('div');
        warning.className = 'vyg-tiles-warning';
        warning.textContent = 'Подложка недоступна. Показаны точки из справочника.';
        document.body.appendChild(warning);
        let count = 0;
        const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 19,
            attribution: '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap</a> · ' +
                         '<a href="https://www.openstreetmap.org/fixthemap">Сообщить об ошибке</a>'
        });
        tiles.on('tileload', () => {
            count++;
            warning.style.display = 'none';
        });
        tiles.on('tileerror', () => {
            if (!count) warning.style.display = 'block';
        });
        map.attributionControl.setPrefix(false);
        map.setView([54.750, 55.982], 12);
        tiles.addTo(map);
        markerLayer = L.layerGroup().addTo(map);
        map.on('moveend zoomend', paintMarkers);
        bridge.loaded();
    } catch (error) {
        console.error(error);
        bridge.error();
    }
}

