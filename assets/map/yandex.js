let map;
let bridge;
let cluster;
const markers = new Map();

function resizeMap() {
    map.container.fitToViewport();
}

function plainText(value) {
    const node = document.createElement('span');
    node.textContent = value;
    return node.innerHTML;
}

function replaceStores(points) {
    cluster.removeAll();
    markers.clear();
    const layer = [];
    for (const point of points) {
        const marker = new ymaps.Placemark(point[1], {
            iconContent: point[3], hintContent: plainText(point[2])
        }, {preset: 'islands#circleIcon', iconColor: point[4]});
        marker.events.add('click', () => bridge.choose(point[0]));
        markers.set(point[0], marker);
        layer.push(marker);
    }
    cluster.add(layer);
    if (points.length > 1) {
        map.setBounds(cluster.getBounds(), {checkZoomRange: true, zoomMargin: 32});
    } else if (points.length === 1) {
        map.setCenter(points[0][1], 15);
    } else {
        map.setCenter([54.750, 55.982], 12);
    }
}

function selectStore(id) {
    const marker = markers.get(id);
    if (marker) map.setCenter(marker.geometry.getCoordinates(), 16);
}

function start(channel) {
    bridge = channel.objects.bridge;
    const api = document.createElement('script');
    api.src = API_URL;
    api.onerror = () => bridge.error();
    api.onload = () => {
        if (!window.ymaps) { bridge.error(); return; }
        ymaps.ready(() => {
            try {
                map = new ymaps.Map('map', {
                    center: [54.750, 55.982], zoom: 12, controls: ['zoomControl']
                });
                cluster = new ymaps.Clusterer({clusterDisableClickZoom: false, gridSize: 64});
                map.geoObjects.add(cluster);
                bridge.loaded();
            } catch (error) {
                bridge.error();
            }
        }, () => bridge.error());
    };
    document.head.appendChild(api);
}

