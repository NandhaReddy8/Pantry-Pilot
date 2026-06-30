// Global Application State
const STATE = {
    selectedAddressId: "",
    selectedRestaurantId: "",
    selectedDineoutRestaurantId: "",
    selectedDineoutRestaurantName: "",
    selectedSlotId: "",
    selectedSlotTime: "",
    selectedSlotItemId: "",
    activeTab: "dashboard",
    refreshInterval: null,
    chatHistory: []
};

// On Page Load
document.addEventListener("DOMContentLoaded", () => {
    // Initial data fetch
    checkSystemHealth();
    checkTokenStatus();
    loadPantryData();
    loadReplenishmentPredictions();
    fetchAddresses();
    loadPreferences();

    // Setup drag and drop for receipt upload
    const uploadZone = document.getElementById("upload-zone");
    const fileInput = document.getElementById("receipt-file-input");

    uploadZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        uploadZone.style.borderColor = "var(--primary)";
    });

    uploadZone.addEventListener("dragleave", () => {
        uploadZone.style.borderColor = "var(--border-glass)";
    });

    uploadZone.addEventListener("drop", (e) => {
        e.preventDefault();
        uploadZone.style.borderColor = "var(--border-glass)";
        if (e.dataTransfer.files.length > 0) {
            fileInput.files = e.dataTransfer.files;
            document.getElementById("selected-file-name").textContent = `Selected: ${e.dataTransfer.files[0].name}`;
        }
    });

    fileInput.addEventListener("change", () => {
        if (fileInput.files.length > 0) {
            document.getElementById("selected-file-name").textContent = `Selected: ${fileInput.files[0].name}`;
        }
    });
});

// Tab Navigation Manager
function switchTab(tabId) {
    // Update active state in sidebar
    document.querySelectorAll(".nav-item").forEach(btn => btn.classList.remove("active"));
    const activeBtn = document.getElementById(`nav-btn-${tabId}`);
    if (activeBtn) activeBtn.classList.add("active");

    // Show active section
    document.querySelectorAll(".view-section").forEach(sec => sec.classList.remove("active"));
    const activeSec = document.getElementById(`view-${tabId}`);
    if (activeSec) activeSec.classList.add("active");

    // Update Header titles dynamically
    const pageTitle = document.getElementById("page-title");
    const pageSubtitle = document.getElementById("page-subtitle");

    switch(tabId) {
        case "dashboard":
            pageTitle.textContent = "Pantry Dashboard";
            pageSubtitle.textContent = "Real-time household grocery & pantry inventory status";
            checkSystemHealth();
            checkTokenStatus();
            loadPantryData();
            loadReplenishmentPredictions();
            break;
        case "instamart":
            pageTitle.textContent = "Instamart Playground";
            pageSubtitle.textContent = "Search groceries and update your live Instamart cart";
            loadCart();
            break;
        case "food":
            pageTitle.textContent = "Swiggy Food Discovery";
            pageSubtitle.textContent = "Explore restaurants and build delivery meal orders";
            break;
        case "dineout":
            pageTitle.textContent = "Dineout Table Bookings";
            pageSubtitle.textContent = "Book free dining tables and discover restaurant slots";
            // Set default date to today
            const today = new Date().toISOString().split('T')[0];
            document.getElementById("dineout-date-input").value = today;
            break;
        case "orchestrator":
            pageTitle.textContent = "Receipt OCR Orchestrator";
            pageSubtitle.textContent = "Upload receipts to test the end-to-end LangGraph auto-replenishment pipeline";
            break;
        case "agent":
            pageTitle.textContent = "Grocery Autopilot";
            pageSubtitle.textContent = "Ask questions, forecast replenishment dates, and automatically fill your cart";
            break;
        case "diet":
            pageTitle.textContent = "Conversational Diet Assistant";
            pageSubtitle.textContent = "Personalized meal planning integrated with Swiggy Food and Instamart";
            fetchAddresses();
            break;
    }
    STATE.activeTab = tabId;
}

// System Health Checker
async function checkSystemHealth() {
    try {
        const response = await fetch("/api/v1/health");
        const data = await response.json();
        
        // Update connection tags
        updateHealthIndicator("status-postgres", data.services.postgres);
        updateHealthIndicator("status-redis", data.services.redis);
        updateHealthIndicator("status-qdrant", data.services.qdrant);
        updateHealthIndicator("status-ollama", data.services.ollama);
    } catch (err) {
        console.error("Health check request failed", err);
    }
}

// Token Status Checker
async function checkTokenStatus() {
    try {
        const tokenBadge = document.getElementById("auth-token-badge");
        const tokenResponse = await fetch("/api/v1/orders?limit=1");
        if (tokenResponse.ok) {
            tokenBadge.textContent = "Swiggy Authenticated";
            tokenBadge.className = "token-badge valid";
        } else {
            tokenBadge.textContent = "No Token / Expired";
            tokenBadge.className = "token-badge expired";
        }
    } catch (err) {
        console.error("Token status check failed", err);
    }
}

function updateHealthIndicator(id, serviceStatus) {
    const indicator = document.getElementById(id);
    if (!indicator) return;
    
    if (serviceStatus === "connected") {
        indicator.className = "status-indicator connected";
    } else {
        indicator.className = "status-indicator error";
        indicator.title = serviceStatus; // show error log on hover
    }
}

// -------------------------
// DASHBOARD VIEW
// -------------------------
async function loadPantryData() {
    try {
        // Fetch Pantry Items
        const resItems = await fetch("/api/v1/pantry");
        const dataItems = await resItems.json();
        
        const tableBody = document.getElementById("pantry-table-body");
        if (dataItems.success && dataItems.items.length > 0) {
            document.getElementById("stats-total-items").textContent = dataItems.items.length;
            
            // Calculate how many items are due for replenishment
            let dueCount = 0;
            const now = new Date();
            
            tableBody.innerHTML = dataItems.items.map(item => {
                const isDue = item.next_replenishment_due && new Date(item.next_replenishment_due) <= now;
                if (isDue) dueCount++;
                
                const dueDateStr = item.next_replenishment_due 
                    ? new Date(item.next_replenishment_due).toLocaleDateString()
                    : "Not scheduled";
                
                return `
                    <tr>
                        <td><strong>${item.name}</strong></td>
                        <td><span class="badge">${item.category || 'Staples'}</span></td>
                        <td>${item.estimated_consumption_cycle_days || 7} days</td>
                        <td>${item.preferred_quantity} ${item.preferred_unit || 'pcs'}</td>
                        <td>${(item.confidence_score * 100).toFixed(0)}%</td>
                        <td class="${isDue ? 'text-warning font-bold' : ''}">${dueDateStr}</td>
                    </tr>
                `;
            }).join("");
            
            document.getElementById("stats-due-items").textContent = dueCount;
        } else {
            document.getElementById("stats-total-items").textContent = "0";
            document.getElementById("stats-due-items").textContent = "0";
            tableBody.innerHTML = `<tr><td colspan="6" class="text-center text-muted">No pantry items registered. Try uploading a receipt!</td></tr>`;
        }

        // Fetch Purchases Logs
        const resPurchases = await fetch("/api/v1/purchases");
        const dataPurchases = await resPurchases.json();
        
        const historyList = document.getElementById("purchase-history-list");
        if (dataPurchases.success && dataPurchases.purchases.length > 0) {
            document.getElementById("stats-recent-purchases").textContent = dataPurchases.purchases.length;
            
            historyList.innerHTML = dataPurchases.purchases.map(p => {
                const dateStr = p.purchased_at ? new Date(p.purchased_at).toLocaleString() : "Unknown date";
                return `
                    <div class="history-item">
                        <div class="history-header">
                            <span>${p.item_name}</span>
                            <span class="text-info">₹${p.price || '0.00'}</span>
                        </div>
                        <div style="font-size: 13px; color: var(--text-secondary); margin-top: 2px;">
                            Quantity: ${p.quantity} ${p.unit || ''} | Source: <span class="badge">${p.source}</span>
                        </div>
                        <div class="history-meta">${dateStr}</div>
                    </div>
                `;
            }).join("");
        } else {
            document.getElementById("stats-recent-purchases").textContent = "0";
            historyList.innerHTML = `<p class="text-muted text-center" style="padding: 20px;">No purchase records found.</p>`;
        }

    } catch (err) {
        console.error("Failed to load dashboard data", err);
    }
}

// -------------------------
// REPLENISHMENT PREDICTIONS
// -------------------------
let _replenishmentItems = [];

async function syncSwiggyOrders() {
    const btn = document.getElementById("btn-sync-orders");
    btn.textContent = "Syncing...";
    btn.disabled = true;

    try {
        const res = await fetch("/api/v1/pantry/sync-orders", { method: "POST" });
        const data = await res.json();

        if (data.success) {
            alert(data.message);
            loadPantryData();
            loadReplenishmentPredictions();
        } else {
            alert(`Sync failed: ${data.error || "Unknown error"}`);
        }
    } catch (err) {
        alert(`Sync error: ${err.message || err}`);
    } finally {
        btn.textContent = "Sync Swiggy Orders";
        btn.disabled = false;
    }
}

async function loadReplenishmentPredictions() {
    const container = document.getElementById("replenishment-list");
    const addAllBtn = document.getElementById("btn-add-all-due");
    const daysSelect = document.getElementById("replenish-days-select");
    const days = daysSelect ? daysSelect.value : 0;

    try {
        const res = await fetch(`/api/v1/pantry/replenishment?days_ahead=${days}`);
        const data = await res.json();

        if (!data.success || !data.items || data.items.length === 0) {
            const msg = days === "0" || days === 0
                ? "No pantry items found. Upload a receipt or sync your Swiggy orders to get started."
                : `No items due for replenishment in the next ${days} days.`;
            container.innerHTML = `<p class="text-muted text-center" style="padding: 20px;">${msg}</p>`;
            addAllBtn.style.display = "none";
            _replenishmentItems = [];
            return;
        }

        // Only show "Add All" for items that are actually due (overdue or urgent)
        const dueItems = data.items.filter(i => i.urgency === "overdue" || i.urgency === "urgent");
        _replenishmentItems = dueItems;
        addAllBtn.style.display = dueItems.length > 0 ? "inline-block" : "none";

        container.innerHTML = `<div style="display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px;">` +
            data.items.map(item => {
                const urgencyColor = item.urgency === "overdue" ? "#e74c3c"
                    : item.urgency === "urgent" ? "#f39c12"
                    : item.urgency === "upcoming" ? "#3498db"
                    : "#27ae60";
                const urgencyLabel = item.urgency === "overdue" ? `Overdue by ${Math.abs(item.days_until_due)} day(s)`
                    : item.urgency === "urgent" ? `Due in ${item.days_until_due} day(s)`
                    : `Due in ${item.days_until_due} day(s)`;
                const dueDate = item.next_replenishment_due
                    ? new Date(item.next_replenishment_due).toLocaleDateString()
                    : "Unknown";
                const qty = item.preferred_quantity || 1;
                const unit = item.preferred_unit || "pcs";
                const showCartBtn = item.urgency === "overdue" || item.urgency === "urgent" || item.urgency === "upcoming";

                return `
                    <div style="border: 1px solid var(--border-glass); border-left: 4px solid ${urgencyColor}; border-radius: 8px; padding: 14px; background: var(--bg-card);">
                        <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 8px;">
                            <strong style="font-size: 14px;">${item.name}</strong>
                            <span style="font-size: 11px; padding: 2px 8px; border-radius: 4px; background: ${urgencyColor}20; color: ${urgencyColor}; font-weight: 600;">${item.urgency.toUpperCase()}</span>
                        </div>
                        <div style="font-size: 12px; color: var(--text-secondary); margin-bottom: 6px;">
                            ${item.category || "General"} | Cycle: ${item.estimated_cycle_days} days
                        </div>
                        <div style="font-size: 12px; color: var(--text-secondary); margin-bottom: 10px;">
                            Qty: ${qty} ${unit} | Due: ${dueDate} | <span style="color: ${urgencyColor}; font-weight: 600;">${urgencyLabel}</span>
                        </div>
                        ${showCartBtn ? `<button class="btn btn-sm btn-primary" onclick="addReplenishItemToCart('${item.name.replace(/'/g, "\\'")}', ${qty})" style="width: 100%;">Add to Cart</button>` : `<div style="text-align: center; font-size: 12px; color: #27ae60; font-weight: 500;">Stocked</div>`}
                    </div>
                `;
            }).join("") + `</div>`;

    } catch (err) {
        console.error("Failed to load replenishment predictions", err);
        container.innerHTML = `<p class="text-danger text-center" style="padding: 20px;">Failed to load predictions.</p>`;
    }
}

async function addReplenishItemToCart(itemName, quantity) {
    try {
        const searchUrl = `/api/v1/products/search?query=${encodeURIComponent(itemName)}&address_id=${STATE.selectedAddressId}`;
        const searchRes = await fetch(searchUrl);
        const searchData = await searchRes.json();
        const products = searchData.raw_result?.structuredContent?.products || searchData.products;

        if (!products || products.length === 0) {
            alert(`Could not find "${itemName}" on Instamart. Try searching manually.`);
            return;
        }

        const product = products[0];
        const variation = product.variations && product.variations.length > 0 ? product.variations[0] : null;
        const itemId = variation ? variation.spinId : (product.productId || product.id);
        const qty = Math.max(1, Math.round(quantity));

        const payload = [{ item_id: itemId, quantity: qty }];
        const cartRes = await fetch(`/api/v1/cart?address_id=${STATE.selectedAddressId}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        if (cartRes.ok) {
            alert(`Added "${product.displayName || product.name}" (Qty: ${qty}) to cart!`);
            loadCart();
        } else {
            const err = await cartRes.json();
            alert(`Failed to add: ${JSON.stringify(err.detail || err)}`);
        }
    } catch (err) {
        alert(`Error: ${err.message || err}`);
    }
}

async function addAllDueToCart() {
    if (_replenishmentItems.length === 0) return;
    if (!confirm(`Add ${_replenishmentItems.length} due item(s) to your Instamart cart?`)) return;

    let added = 0, failed = 0;
    for (const item of _replenishmentItems) {
        try {
            const searchUrl = `/api/v1/products/search?query=${encodeURIComponent(item.name)}&address_id=${STATE.selectedAddressId}`;
            const searchRes = await fetch(searchUrl);
            const searchData = await searchRes.json();
            const products = searchData.raw_result?.structuredContent?.products || searchData.products;

            if (!products || products.length === 0) { failed++; continue; }

            const product = products[0];
            const variation = product.variations && product.variations.length > 0 ? product.variations[0] : null;
            const itemId = variation ? variation.spinId : (product.productId || product.id);
            const qty = Math.max(1, Math.round(item.preferred_quantity || 1));

            const cartRes = await fetch(`/api/v1/cart?address_id=${STATE.selectedAddressId}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify([{ item_id: itemId, quantity: qty }])
            });

            if (cartRes.ok) { added++; } else { failed++; }
        } catch { failed++; }
    }

    alert(`Done! Added ${added} item(s) to cart.${failed > 0 ? ` ${failed} item(s) could not be added.` : ""}`);
    loadCart();
}

// -------------------------
// INSTAMART VIEW
// -------------------------
async function fetchAddresses() {
    try {
        const response = await fetch("/api/v1/addresses");
        const data = await response.json();
        const addresses = data.raw_result?.structuredContent?.addresses || data.addresses;
        
        const select = document.getElementById("im-address-select");
        const dietSelect = document.getElementById("diet-address-select");
        
        const optionsHtml = (addresses && addresses.length > 0)
            ? addresses.map(addr => {
                const tagStr = addr.addressTag ? `[${addr.addressTag}] ` : "";
                const lineStr = addr.addressLine || "";
                const displayStr = lineStr.length > 80 ? lineStr.substring(0, 77) + "..." : lineStr;
                return `<option value="${addr.id}">${tagStr}${displayStr}</option>`;
            }).join("")
            : `<option value="">No addresses found. Check token!</option>`;
            
        if (select) select.innerHTML = optionsHtml;
        if (dietSelect) dietSelect.innerHTML = optionsHtml;
        
        if (addresses && addresses.length > 0) {
            STATE.selectedAddressId = addresses[0].id;
            
            // Listen for user address change
            if (select) {
                select.addEventListener("change", (e) => {
                    STATE.selectedAddressId = e.target.value;
                    if (dietSelect) dietSelect.value = e.target.value;
                });
            }
            if (dietSelect) {
                dietSelect.addEventListener("change", (e) => {
                    STATE.selectedAddressId = e.target.value;
                    if (select) select.value = e.target.value;
                });
            }
        }
    } catch (err) {
        console.error("Error loading Swiggy addresses", err);
    }
}
async function searchInstamart() {
    const query = document.getElementById("im-search-input").value.trim();
    if (!query) return;
    
    const resultsContainer = document.getElementById("im-search-results");
    resultsContainer.innerHTML = `<p class="text-muted text-center w-full">Searching Swiggy catalog...</p>`;

    try {
        const url = `/api/v1/products/search?query=${encodeURIComponent(query)}&address_id=${STATE.selectedAddressId}`;
        const response = await fetch(url);
        const data = await response.json();
        const products = data.raw_result?.structuredContent?.products || data.products;

        if (products && products.length > 0) {
            resultsContainer.innerHTML = products.map(prod => {
                const name = prod.displayName || prod.name || '';
                const variation = prod.variations && prod.variations.length > 0 ? prod.variations[0] : null;
                const itemId = variation ? variation.spinId : (prod.productId || prod.id);
                const price = variation ? (variation.price?.offerPrice || variation.price?.mrp) : (prod.price || 0);
                const weight = variation ? variation.quantityDescription : (prod.weight || '');
                const imageUrl = variation ? variation.imageUrl : '';
                
                return `
                    <div class="product-card" style="display: flex; flex-direction: column; min-height: 220px;">
                        ${imageUrl ? `<div style="text-align: center; margin-bottom: 10px;"><img src="${imageUrl}" alt="${name}" style="height: 80px; object-fit: contain; border-radius: 6px;"></div>` : ''}
                        <div style="flex-grow: 1;">
                            <div class="product-title" style="display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; height: 36px; line-height: 18px; margin-bottom: 4px;">${name}</div>
                            <div style="font-size: 11px; color: var(--text-muted); margin-bottom: 8px;">${prod.brand || ''} | ${weight}</div>
                        </div>
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-top: auto;">
                            <span class="product-price">₹${price}</span>
                            <button class="btn btn-sm btn-primary" onclick="addToCart('${itemId}', 1)">➕ Add</button>
                        </div>
                    </div>
                `;
            }).join("");
        } else {
            resultsContainer.innerHTML = `<p class="text-muted text-center w-full">No matching items found at this location.</p>`;
        }
    } catch (err) {
        resultsContainer.innerHTML = `<p class="text-danger text-center w-full">Error: ${err.message || err}</p>`;
    }
}

async function loadCart() {
    const cartContainer = document.getElementById("im-cart-container");
    const footer = document.getElementById("im-cart-footer");
    
    try {
        const response = await fetch("/api/v1/cart");
        const data = await response.json();
        const items = data.raw_result?.structuredContent?.items || data.items;
        const billBreakdown = data.raw_result?.structuredContent?.billBreakdown || data.billBreakdown;
        
        if (items && items.length > 0) {
            cartContainer.innerHTML = items.map(item => `
                <div class="cart-item">
                    <div>
                        <div style="font-weight: 600; font-size: 13px;">${item.name}</div>
                        <div style="font-size: 11px; color: var(--text-secondary);">Qty: ${item.quantity} | ₹${item.price} each</div>
                    </div>
                    <button class="btn btn-sm btn-secondary text-danger" onclick="removeFromCart('${item.item_id || item.itemId}')">❌</button>
                </div>
            `).join("");
            
            document.getElementById("im-cart-total").textContent = `₹${billBreakdown?.total || '0.00'}`;
            footer.style.display = "block";
        } else {
            cartContainer.innerHTML = `<p class="text-muted text-center" style="padding: 20px;">Cart is empty.</p>`;
            footer.style.display = "none";
        }
    } catch (err) {
        cartContainer.innerHTML = `<p class="text-danger text-center">Failed to load cart status.</p>`;
    }
}

async function addToCart(itemId, qty) {
    try {
        const payload = [{ item_id: itemId, quantity: qty }];
        const response = await fetch(`/api/v1/cart?address_id=${STATE.selectedAddressId}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        if (response.ok) {
            loadCart();
        } else {
            const err = await response.json();
            alert(`Error adding to cart: ${JSON.stringify(err.detail || err)}`);
        }
    } catch (err) {
        alert("Failed to update cart");
    }
}

async function removeFromCart(itemId) {
    // In our backend, updating item quantity to 0 removes it
    try {
        const payload = [{ item_id: itemId, quantity: 0 }];
        const response = await fetch(`/api/v1/cart?address_id=${STATE.selectedAddressId}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        if (response.ok) {
            loadCart();
        }
    } catch (err) {
        console.error(err);
    }
}

async function clearCart() {
    try {
        const response = await fetch("/api/v1/cart", { method: "DELETE" });
        if (response.ok) {
            loadCart();
        }
    } catch (err) {
        console.error(err);
    }
}

async function checkoutInstamart() {
    if (!confirm("Are you sure you want to trigger testing order checkout? (Places test order)")) return;
    
    try {
        const response = await fetch(`/api/v1/order/checkout?address_id=${STATE.selectedAddressId}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ confirmed: true })
        });
        const data = await response.json();
        alert(`Checkout Triggered! Server response:\n${JSON.stringify(data)}`);
        loadCart();
    } catch (err) {
        alert("Checkout failed");
    }
}

// -------------------------
// SWIGGY FOOD VIEW
// -------------------------
async function searchFoodRestaurants() {
    const query = document.getElementById("food-search-input").value.trim();
    if (!query) return;

    const list = document.getElementById("food-restaurants-results");
    list.innerHTML = `<p class="text-muted text-center">Locating nearby restaurants...</p>`;

    try {
        const url = `/api/v1/food/restaurants/search?query=${encodeURIComponent(query)}&address_id=${STATE.selectedAddressId}`;
        const response = await fetch(url);
        const data = await response.json();
        const restaurants = data.raw_result?.structuredContent?.restaurants || data.restaurants;

        if (restaurants && restaurants.length > 0) {
            list.innerHTML = restaurants.map(rest => {
                const img = rest.imageUrl || '';
                const rating = rest.avgRating || rest.rating || 'N/A';
                const cuisines = rest.cuisines?.join(", ") || '';
                const cost = rest.costForTwo || '₹200 for two';
                const time = rest.deliveryTimeRange || rest.slaString || '';
                
                return `
                    <div class="restaurant-card" onclick="loadFoodMenu('${rest.id}', '${rest.name}')" style="display: flex; gap: 16px; align-items: center;">
                        ${img ? `<img src="${img}" alt="${rest.name}" style="width: 70px; height: 70px; object-fit: cover; border-radius: 8px;">` : ''}
                        <div style="flex-grow: 1;">
                            <div style="font-weight:700; font-size: 15px;">${rest.name}</div>
                            <div style="font-size:12px; color: var(--text-secondary); margin-top:2px;">
                                ⭐ ${rating} | ${cost} | ⏱️ ${time}
                            </div>
                            <div style="font-size:11px; color: var(--text-muted); margin-top:2px; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden;">${cuisines}</div>
                        </div>
                        <span style="font-size:18px; color: var(--primary);">➔</span>
                    </div>
                `;
            }).join("");
        } else {
            list.innerHTML = `<p class="text-muted text-center">No restaurants matched this query nearby.</p>`;
        }
    } catch (err) {
        list.innerHTML = `<p class="text-danger text-center">Error: ${err.message || err}</p>`;
    }
}

async function loadFoodMenu(restaurantId, restaurantName) {
    STATE.selectedRestaurantId = restaurantId;
    
    const menuTitle = document.getElementById("food-menu-title");
    const itemsContainer = document.getElementById("food-menu-items");
    
    menuTitle.textContent = restaurantName;
    itemsContainer.innerHTML = `<p class="text-muted text-center">Retrieving menu details...</p>`;

    try {
        const url = `/api/v1/food/restaurant/${restaurantId}/menu?address_id=${STATE.selectedAddressId}`;
        const response = await fetch(url);
        const data = await response.json();
        const menu = data.raw_result?.structuredContent?.menu || data.menu;

        if (menu && menu.length > 0) {
            itemsContainer.innerHTML = menu.map(item => {
                const img = item.imageUrl || '';
                
                return `
                    <div style="padding: 16px 0; border-bottom:1px solid var(--border-glass); display:flex; gap: 12px; align-items:center;">
                        ${img ? `<img src="${img}" alt="${item.name}" style="width: 60px; height: 60px; object-fit: cover; border-radius: 6px;">` : ''}
                        <div style="flex-grow: 1;">
                            <div style="font-size:13px; font-weight:600;">${item.name}</div>
                            <div style="font-size:11px; color: var(--text-muted); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; margin-top: 2px;">${item.description || ''}</div>
                            <div style="font-size:12px; color: var(--secondary); font-weight:700; margin-top:4px;">₹${item.price}</div>
                        </div>
                        <button class="btn btn-sm btn-primary" onclick="addFoodToCart('${item.id}', '${restaurantName}')">➕ Add</button>
                    </div>
                `;
            }).join("");
        } else {
            itemsContainer.innerHTML = `<p class="text-muted text-center">No menu items returned.</p>`;
        }
    } catch (err) {
        itemsContainer.innerHTML = `<p class="text-danger text-center">Failed to load restaurant menu.</p>`;
    }
}

async function addFoodToCart(itemId, restaurantName) {
    try {
        const payload = [{ item_id: itemId, quantity: 1 }];
        const response = await fetch(`/api/v1/food/cart?restaurant_id=${STATE.selectedRestaurantId}&address_id=${STATE.selectedAddressId}&restaurant_name=${encodeURIComponent(restaurantName)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        if (response.ok) {
            alert("Added item to Swiggy Food cart!");
        } else {
            const err = await response.json();
            alert(`Error: ${JSON.stringify(err.detail || err)}`);
        }
    } catch (err) {
        alert("Request failed");
    }
}

// -------------------------
// DINEOUT VIEW
// -------------------------
async function searchDineoutRestaurants() {
    const query = document.getElementById("dineout-search-input").value.trim();
    if (!query) return;

    const list = document.getElementById("dineout-restaurants-results");
    list.innerHTML = `<p class="text-muted text-center">Searching Dineout listings...</p>`;

    try {
        const url = `/api/v1/dineout/restaurants/search?query=${encodeURIComponent(query)}&address_id=${STATE.selectedAddressId}`;
        const response = await fetch(url);
        const data = await response.json();
        const restaurants = data.raw_result?.structuredContent?.restaurants || data.restaurants;

        if (restaurants && restaurants.length > 0) {
            list.innerHTML = restaurants.map(rest => `
                <div class="restaurant-card" onclick="selectDineoutRestaurant('${rest.id}', '${rest.name}')">
                    <div>
                        <div style="font-weight:700;">${rest.name}</div>
                        <div style="font-size:12px; color: var(--text-secondary); margin-top:2px;">
                            ⭐ ${rest.rating || 'N/A'} | Area: ${rest.area || ''}
                        </div>
                        <div style="font-size:11px; color: var(--text-muted); margin-top:2px;">
                            Offers: ${rest.offersSummary || 'No active discount'}
                        </div>
                    </div>
                    <span style="font-size:18px;">➔</span>
                </div>
            `).join("");
        } else {
            list.innerHTML = `<p class="text-muted text-center">No Dineout spots found matching this name nearby.</p>`;
        }
    } catch (err) {
        list.innerHTML = `<p class="text-danger text-center">Error: ${err.message || err}</p>`;
    }
}

function selectDineoutRestaurant(restId, restName) {
    STATE.selectedDineoutRestaurantId = restId;
    STATE.selectedDineoutRestaurantName = restName;
    
    const container = document.getElementById("slots-options-container");
    container.innerHTML = `
        <div style="background-color: var(--primary-glow); padding: 12px; border-radius: 8px; font-weight:600; text-align:center;">
            📍 Selected: ${restName}
        </div>
        <p class="text-muted text-center" style="margin-top: 10px;">Select date and check slots.</p>
    `;
    
    document.getElementById("btn-book-table").disabled = true;
}

async function checkSlots() {
    if (!STATE.selectedDineoutRestaurantId) {
        alert("Please select a restaurant first.");
        return;
    }
    
    const dateInput = document.getElementById("dineout-date-input").value;
    if (!dateInput) {
        alert("Please pick a date.");
        return;
    }

    const container = document.getElementById("slots-options-container");
    container.innerHTML = `<p class="text-muted text-center">Querying slot availability...</p>`;

    try {
        const url = `/api/v1/dineout/availability?restaurant_id=${STATE.selectedDineoutRestaurantId}&date=${dateInput}`;
        const response = await fetch(url);
        const data = await response.json();
        const slots = data.raw_result?.structuredContent?.slots || data.slots;

        if (slots && slots.length > 0) {
            container.innerHTML = `
                <div style="background-color: var(--primary-glow); padding: 8px; border-radius: 8px; margin-bottom:12px; font-size:13px; text-align:center;">
                    Selected: <strong>${STATE.selectedDineoutRestaurantName}</strong>
                </div>
                <label style="font-size:12px; color:var(--text-secondary);">Select Slot Time</label>
                <select id="slot-select" class="form-select" style="margin-top:4px;" onchange="updateSelectedSlot(this)">
                    <option value="">-- Choose Time Slot --</option>
                    ${slots.map(slot => `
                        <option value="${slot.id}" data-time="${slot.time}" data-item="${slot.itemId}">${slot.time} (${slot.offerDetails || 'Free Booking'})</option>
                    `).join("")}
                </select>
            `;
        } else {
            container.innerHTML = `<p class="text-warning text-center">No available reservation slots returned for this date.</p>`;
        }
    } catch (err) {
        container.innerHTML = `<p class="text-danger text-center">Failed to fetch slots.</p>`;
    }
}

function updateSelectedSlot(selectEl) {
    const option = selectEl.options[selectEl.selectedIndex];
    if (option && option.value) {
        STATE.selectedSlotId = option.value;
        STATE.selectedSlotTime = option.getAttribute("data-time");
        STATE.selectedSlotItemId = option.getAttribute("data-item");
        document.getElementById("btn-book-table").disabled = false;
    } else {
        document.getElementById("btn-book-table").disabled = true;
    }
}

async function bookTable() {
    try {
        const guests = parseInt(document.getElementById("dineout-guests").value) || 2;
        const payload = {
            restaurant_id: STATE.selectedDineoutRestaurantId,
            slot_id: STATE.selectedSlotId,
            item_id: STATE.selectedSlotItemId,
            reservation_time: STATE.selectedSlotTime,
            guest_count: guests,
            confirmed: true
        };

        const response = await fetch("/api/v1/dineout/book", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await response.json();
        alert(`Booking Status:\n${JSON.stringify(data)}`);
    } catch (err) {
        alert("Booking failed");
    }
}

// -------------------------
// RECEIPT ORCHESTRATOR VIEW
// -------------------------
async function uploadAndProcessReceipt() {
    const fileInput = document.getElementById("receipt-file-input");
    const logBox = document.getElementById("orchestrator-logs");
    const badge = document.getElementById("workflow-badge");

    if (fileInput.files.length === 0) {
        alert("Please select or drop a receipt image first.");
        return;
    }

    // Set UI to loading/active states
    badge.textContent = "Processing";
    badge.className = "badge text-warning";
    logBox.textContent = `[System Log] Started LangGraph Receipt Orchestration workflow...\n[System Log] Preprocessing receipt image...\n`;

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);

    try {
        const addressId = STATE.selectedAddressId;
        const response = await fetch(`/api/v1/process-receipt?address_id=${addressId}`, {
            method: "POST",
            body: formData
        });
        const data = await response.json();

        if (response.ok && data.success) {
            badge.textContent = "Completed";
            badge.className = "badge text-success";
            
            // Format log block
            let logs = `[System Log] Receipt preprocessed successfully!\n`;
            logs += `[System Log] Extracted text normalized by Groq reasoning models...\n\n`;
            
            logs += `==== [Parsed Items from OCR] ====\n`;
            data.parsed_items.forEach(item => {
                logs += `- ${item.name} | Qty: ${item.quantity} | Price: ₹${item.price} | Unit: ${item.unit || 'N/A'} | Category: ${item.category || 'N/A'}\n`;
            });
            
            logs += `\n==== [Semantic Qdrant matches & live Instamart SKUs] ====\n`;
            data.matched_items.forEach(match => {
                const receiptName = match.raw_name || "Unknown";
                const sku = match.sku_info?.selected_sku;
                const swiggyName = sku?.name || "No Match";
                const priceVal = sku?.price !== undefined ? `₹${sku.price}` : "N/A";
                const confidenceVal = match.sku_info?.confidence !== undefined ? match.sku_info.confidence : 0;
                const categoryVal = match.category || "N/A";
                logs += `Matched: "${receiptName}" ➔ "${swiggyName}" | Price: ${priceVal} | Category: ${categoryVal} (Confidence: ${(confidenceVal * 100).toFixed(0)}%)\n`;
            });

            logs += `\n==== [Auto-added to Instamart Cart] ====\n`;
            if (data.cart_warning) {
                logs += `⚠️ [Cart Warning] ${data.cart_warning}\n`;
            }
            data.cart_items_added.forEach(item => {
                const priceStr = item.price !== undefined ? ` | Price: ₹${item.price}` : "";
                const catStr = item.category ? ` | Category: ${item.category}` : "";
                logs += `Added: ${item.name} (Qty: ${item.quantity}${priceStr}${catStr})\n`;
            });

            if (data.needs_user_clarification) {
                logs += `\n⚠️ [Caution] User clarification flagged! Reason: ${data.clarification_reason}\n`;
            }

            if (data.execution_time_seconds !== undefined) {
                logs += `\n⏱️ [Performance] Total pipeline execution time: ${data.execution_time_seconds} seconds\n`;
            }

            logBox.textContent += logs;
            loadPantryData();
            loadReplenishmentPredictions();
        } else {
            badge.textContent = "Failed";
            badge.className = "badge text-danger";
            logBox.textContent += `[Error] Workflow execution failed:\n${JSON.stringify(data.detail || data, null, 2)}`;
        }
    } catch (err) {
        badge.textContent = "Error";
        badge.className = "badge text-danger";
        logBox.textContent += `[Fatal Error] Request failure: ${err.message || err}`;
    }
}

// -------------------------
// CONVERSATIONAL AUTOPILOT AGENT
// -------------------------
function fillAndSendChat(text) {
    document.getElementById("chat-user-input").value = text;
    sendAgentMessage();
}

async function sendAgentMessage() {
    const inputEl = document.getElementById("chat-user-input");
    const message = inputEl.value.trim();
    if (!message) return;

    // Append user message to container
    const container = document.getElementById("chat-messages-container");
    const userBubble = document.createElement("div");
    userBubble.className = "chat-bubble user-bubble";
    userBubble.innerHTML = `<strong>👤 You:</strong> ${escapeHTML(message)}`;
    container.appendChild(userBubble);
    
    // Clear input & scroll to bottom
    inputEl.value = "";
    container.scrollTop = container.scrollHeight;

    // Add loading bubble
    const loadingBubble = document.createElement("div");
    loadingBubble.className = "chat-bubble bot-bubble loading-bubble";
    loadingBubble.innerHTML = `<strong>🤖 Autopilot:</strong> Thinking...`;
    container.appendChild(loadingBubble);
    container.scrollTop = container.scrollHeight;

    // Track user message in history
    STATE.chatHistory.push({ role: "user", content: message });

    try {
        const response = await fetch("/api/v1/agent/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                message: message,
                history: STATE.chatHistory.slice(-10),
                address_id: STATE.selectedAddressId
            })
        });
        const data = await response.json();
        
        // Remove loading bubble
        if (loadingBubble.parentNode) {
            container.removeChild(loadingBubble);
        }

        const replyBubble = document.createElement("div");
        replyBubble.className = "chat-bubble bot-bubble";
        
        // Track assistant message in history
        STATE.chatHistory.push({ role: "assistant", content: data.response || "" });

        // Simple markdown parsing for rendering response nicely
        const formattedResponse = formatMarkdown(data.response || "No response received.");
        replyBubble.innerHTML = `<strong>🤖 Autopilot:</strong> ${formattedResponse}`;
        container.appendChild(replyBubble);
        
        // If items were added to the cart, refresh the cart view in the background
        if (data.items_added && data.items_added.length > 0) {
            loadCart();
        }

        // Dynamically update the suggested questions chips based on agent recommendations
        const chipsContainer = document.getElementById("chat-suggested-chips");
        if (chipsContainer && data.suggested_questions && data.suggested_questions.length > 0) {
            chipsContainer.innerHTML = data.suggested_questions.map(q => {
                let icon = "💡";
                if (q.toLowerCase().includes("add") || q.toLowerCase().includes("cart") || q.toLowerCase().includes("buy") || q.toLowerCase().includes("replenish")) {
                    icon = "🛒";
                }
                return `<button class="btn btn-sm btn-secondary" onclick="fillAndSendChat('${q.replace(/'/g, "\\'")}')">${icon} ${escapeHTML(q)}</button>`;
            }).join("");
        }
        
    } catch (err) {
        if (loadingBubble.parentNode) {
            container.removeChild(loadingBubble);
        }
        const errorBubble = document.createElement("div");
        errorBubble.className = "chat-bubble bot-bubble text-danger";
        errorBubble.innerHTML = `<strong>🤖 Autopilot:</strong> Failed to fetch agent response. Reason: ${err.message || err}`;
        container.appendChild(errorBubble);
    }
    container.scrollTop = container.scrollHeight;
}

function escapeHTML(str) {
    return str.replace(/[&<>'"]/g, 
        tag => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[tag] || tag)
    );
}

function formatMarkdown(text) {
    // Basic Markdown converter for bold, lists, lines
    let html = text;
    // Bold
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
    // Bullet lists
    html = html.replace(/^\s*-\s+(.*?)$/gm, '<li>$1</li>');
    html = html.replace(/(<li>.*?<\/li>)/gs, '<ul>$1</ul>');
    // Clean up adjacent uls
    html = html.replace(/<\/ul>\s*<ul>/g, '');
    // Line breaks
    html = html.replace(/\n/g, '<br>');
    return html;
}

// -------------------------
// DIET ASSISTANT AGENT VIEW
// -------------------------
STATE.dietWeeklyPlan = null;
STATE.dietInstamartMatches = [];
STATE.dietFoodMatches = [];
STATE.dietChatHistory = [];

async function generateDietPlan(notesOverride = null) {
    const dietType = document.getElementById("diet-type-select").value;
    const calorieGoal = document.getElementById("diet-calories-input").value.trim();
    const restrictions = document.getElementById("diet-restrictions-input").value.trim();
    const customNotes = notesOverride || "";
    
    const loadingBadge = document.getElementById("diet-loading-badge");
    const summaryContainer = document.getElementById("diet-plan-summary");
    const daysContainer = document.getElementById("diet-days-container");
    const mealsDetailContainer = document.getElementById("diet-meals-detail-container");
    
    const btnAddGroceries = document.getElementById("btn-add-diet-groceries");
    const btnAddMeals = document.getElementById("btn-add-diet-meals");
    
    loadingBadge.style.display = "inline-block";
    summaryContainer.innerHTML = `<p class="text-muted">Synthesizing personalized meal plan & matching live Instamart SKUs + Swiggy Food dishes...</p>`;
    daysContainer.innerHTML = "";
    mealsDetailContainer.style.display = "none";
    
    btnAddGroceries.disabled = true;
    btnAddMeals.disabled = true;

    try {
        const payload = {
            diet_type: dietType,
            calorie_goal: calorieGoal,
            restrictions: restrictions,
            message: customNotes,
            history: STATE.dietChatHistory,
            address_id: STATE.selectedAddressId
        };
        
        const response = await fetch("/api/v1/diet/plan", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        
        const data = await response.json();
        
        if (response.ok && data.success) {
            STATE.dietWeeklyPlan = data.weekly_plan;
            STATE.dietInstamartMatches = data.instamart_matches;
            STATE.dietFoodMatches = data.food_matches;
            
            // Render summary
            summaryContainer.innerHTML = `<strong>Diet Plan Summary:</strong><p style="margin-top: 5px;">${formatMarkdown(data.diet_summary || '')}</p>`;
            
            // Render 7 Days selectors
            const days = Object.keys(data.weekly_plan || {});
            if (days.length > 0) {
                daysContainer.innerHTML = days.map(day => `
                    <button class="btn btn-sm" id="btn-diet-${day.replace(/\s+/g, '')}" onclick="selectDietDay('${day}')">${day}</button>
                `).join("");
                
                // Select Day 1 by default
                selectDietDay(days[0]);
            }
            
            // Render Instamart Recommendations with in-pantry flags
            const groceriesList = document.getElementById("diet-groceries-list");
            if (data.instamart_matches && data.instamart_matches.length > 0) {
                groceriesList.innerHTML = data.instamart_matches.map((item, idx) => {
                    const checkedStr = item.in_pantry ? "" : "checked"; // Unchecked by default if already in pantry
                    const pantryLabel = item.in_pantry ? `<span class="badge" style="background-color: var(--secondary-glow); color: var(--secondary); margin-left: 6px; font-size: 9px; border: 1px solid rgba(96,178,70,0.2);">In Pantry</span>` : "";
                    const pantryStyle = item.in_pantry ? "background-color: rgba(40,44,63,0.02); opacity: 0.85;" : "";

                    return `
                        <div class="shopping-checklist-item" style="${pantryStyle}">
                            <input type="checkbox" id="chk-diet-im-${idx}" data-item-id="${item.item_id}" data-qty="${item.quantity}" ${checkedStr} onchange="updateMacroTracker()">
                            <div class="item-details">
                                <div><strong>${item.name}</strong> ${pantryLabel}</div>
                                <div style="font-size:11px; color: var(--text-muted);">Matches query: "${item.search_term}" (Qty: ${item.quantity})</div>
                            </div>
                            <span class="item-price">₹${item.price || 'N/A'}</span>
                        </div>
                    `;
                }).join("");
                btnAddGroceries.disabled = false;
            } else {
                groceriesList.innerHTML = `<p class="text-muted text-center" style="padding: 15px;">No matching groceries found at this location.</p>`;
            }
            
            // Render Swiggy Food Recommendations
            const mealsList = document.getElementById("diet-meals-list");
            if (data.food_matches && data.food_matches.length > 0) {
                mealsList.innerHTML = data.food_matches.map((item, idx) => `
                    <div class="shopping-checklist-item">
                        <input type="checkbox" id="chk-diet-food-${idx}" data-restaurant-id="${item.restaurant_id}" data-restaurant-name="${item.restaurant_name}" data-item-id="${item.item_id}" checked>
                        <div class="item-details">
                            <div><strong>${item.name}</strong></div>
                            <div style="font-size:11px; color: var(--text-muted);">Restaurant: <strong>${item.restaurant_name}</strong></div>
                            ${item.description ? `<div style="font-size:10px; color: var(--text-muted); font-style: italic;">${item.description}</div>` : ''}
                        </div>
                        <span class="item-price">₹${item.price || 'N/A'}</span>
                    </div>
                `).join("");
                btnAddMeals.disabled = false;
            } else {
                mealsList.innerHTML = `<p class="text-muted text-center" style="padding: 15px;">No prepared diet dishes found nearby.</p>`;
            }
            
            // Initial call to update macro tracker bars
            updateMacroTracker();
            
        } else {
            summaryContainer.innerHTML = `<p class="text-danger">Generation Failed: ${data.detail || 'Unknown error'}</p>`;
        }
    } catch (err) {
        summaryContainer.innerHTML = `<p class="text-danger">Request Failed: ${err.message || err}</p>`;
    } finally {
        loadingBadge.style.display = "none";
    }
}

function selectDietDay(day) {
    if (!STATE.dietWeeklyPlan) return;
    
    // Toggle active styles on buttons
    document.querySelectorAll(".diet-days-grid button").forEach(btn => btn.classList.remove("active-day"));
    const activeBtn = document.getElementById(`btn-diet-${day.replace(/\s+/g, '')}`);
    if (activeBtn) activeBtn.classList.add("active-day");
    
    const dayData = STATE.dietWeeklyPlan[day];
    const mealsDetailContainer = document.getElementById("diet-meals-detail-container");
    
    if (dayData) {
        mealsDetailContainer.style.display = "grid";
        mealsDetailContainer.innerHTML = `
            <div class="diet-meal-card breakfast" onclick="openRecipeModal(\`${(dayData.breakfast || '').replace(/"/g, '&quot;')}\`, 'Breakfast', '${day}')" style="cursor: pointer;">
                <div class="meal-header">
                    <span>Breakfast</span>
                    <span class="meal-icon">🍳</span>
                </div>
                <div class="meal-title">${dayData.breakfast || 'N/A'}</div>
                <div style="font-size: 10px; color: var(--text-muted); margin-top: auto; display: flex; align-items: center; gap: 4px;"><span>📝 View Recipe</span></div>
            </div>
            <div class="diet-meal-card lunch" onclick="openRecipeModal(\`${(dayData.lunch || '').replace(/"/g, '&quot;')}\`, 'Lunch', '${day}')" style="cursor: pointer;">
                <div class="meal-header">
                    <span>Lunch</span>
                    <span class="meal-icon">🥗</span>
                </div>
                <div class="meal-title">${dayData.lunch || 'N/A'}</div>
                <div style="font-size: 10px; color: var(--text-muted); margin-top: auto; display: flex; align-items: center; gap: 4px;"><span>📝 View Recipe</span></div>
            </div>
            <div class="diet-meal-card dinner" onclick="openRecipeModal(\`${(dayData.dinner || '').replace(/"/g, '&quot;')}\`, 'Dinner', '${day}')" style="cursor: pointer;">
                <div class="meal-header">
                    <span>Dinner</span>
                    <span class="meal-icon">🍗</span>
                </div>
                <div class="meal-title">${dayData.dinner || 'N/A'}</div>
                <div style="font-size: 10px; color: var(--text-muted); margin-top: auto; display: flex; align-items: center; gap: 4px;"><span>📝 View Recipe</span></div>
            </div>
            <div class="diet-meal-card snack" onclick="openRecipeModal(\`${(dayData.snack || '').replace(/"/g, '&quot;')}\`, 'Snack', '${day}')" style="cursor: pointer;">
                <div class="meal-header">
                    <span>Snacks / Extra</span>
                    <span class="meal-icon">🍎</span>
                </div>
                <div class="meal-title">${dayData.snack || 'N/A'}</div>
                <div style="font-size: 10px; color: var(--text-muted); margin-top: auto; display: flex; align-items: center; gap: 4px;"><span>📝 View Recipe</span></div>
            </div>
        `;
    }
}

async function addSelectedDietGroceries() {
    const btn = document.getElementById("btn-add-diet-groceries");
    btn.disabled = true;
    
    const checkedItems = [];
    STATE.dietInstamartMatches.forEach((item, idx) => {
        const chk = document.getElementById(`chk-diet-im-${idx}`);
        if (chk && chk.checked) {
            checkedItems.push({
                item_id: item.item_id,
                quantity: item.quantity
            });
        }
    });
    
    if (checkedItems.length === 0) {
        alert("Please select at least one grocery ingredient.");
        btn.disabled = false;
        return;
    }
    
    try {
        const response = await fetch("/api/v1/diet/add-items", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                instamart_items: checkedItems,
                address_id: STATE.selectedAddressId
            })
        });
        
        const data = await response.json();
        if (response.ok && data.instamart_success) {
            alert("Successfully added grocery ingredients to your Instamart Cart!");
        } else {
            alert(`Instamart addition failed: ${data.instamart_error || 'Unknown error'}`);
        }
    } catch (err) {
        alert("Failed to add groceries.");
    } finally {
        btn.disabled = false;
    }
}

async function addSelectedDietMeals() {
    const btn = document.getElementById("btn-add-diet-meals");
    btn.disabled = true;
    
    const checkedItems = [];
    STATE.dietFoodMatches.forEach((item, idx) => {
        const chk = document.getElementById(`chk-diet-food-${idx}`);
        if (chk && chk.checked) {
            checkedItems.push({
                restaurant_id: item.restaurant_id,
                restaurant_name: item.restaurant_name,
                item_id: item.item_id,
                quantity: 1
            });
        }
    });
    
    if (checkedItems.length === 0) {
        alert("Please select at least one restaurant dish.");
        btn.disabled = false;
        return;
    }
    
    try {
        const response = await fetch("/api/v1/diet/add-items", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                food_items: checkedItems,
                address_id: STATE.selectedAddressId
            })
        });
        
        const data = await response.json();
        if (response.ok && data.food_success) {
            alert(`Successfully added meals from ${checkedItems[0].restaurant_name} to your Swiggy Food Cart!`);
        } else {
            alert(`Food addition failed: ${data.food_error || 'Swiggy Food only supports ordering from a single restaurant at a time. Clear your food cart and try again!'}`);
        }
    } catch (err) {
        alert("Failed to add dishes.");
    } finally {
        btn.disabled = false;
    }
}

async function sendDietChatMessage() {
    const input = document.getElementById("diet-chat-input");
    const text = input.value.trim();
    if (!text) return;
    
    input.value = "";
    
    const container = document.getElementById("diet-chat-container");
    
    // Append user bubble
    const userBubble = document.createElement("div");
    userBubble.className = "chat-bubble user-bubble";
    userBubble.style.fontSize = "12px";
    userBubble.style.padding = "6px 10px";
    userBubble.innerHTML = `<strong>You:</strong> ${escapeHTML(text)}`;
    container.appendChild(userBubble);
    container.scrollTop = container.scrollHeight;
    
    // Append loading bubble
    const loadingBubble = document.createElement("div");
    loadingBubble.className = "chat-bubble bot-bubble loading-bubble";
    loadingBubble.style.fontSize = "12px";
    loadingBubble.style.padding = "6px 10px";
    loadingBubble.innerHTML = `<strong>🥗 Assistant:</strong> Adjusting your diet plan...`;
    container.appendChild(loadingBubble);
    container.scrollTop = container.scrollHeight;
    
    STATE.dietChatHistory.push({ role: "user", content: text });
    
    try {
        // Trigger plan regeneration with chat history
        await generateDietPlan(text);
        
        if (loadingBubble.parentNode) {
            container.removeChild(loadingBubble);
        }
        
        const botBubble = document.createElement("div");
        botBubble.className = "chat-bubble bot-bubble";
        botBubble.style.fontSize = "12px";
        botBubble.style.padding = "6px 10px";
        botBubble.innerHTML = `<strong>🥗 Assistant:</strong> I have updated your 7-day meal plan and grocery checklist according to your request!`;
        container.appendChild(botBubble);
        
        STATE.dietChatHistory.push({ role: "assistant", content: "I have updated your 7-day meal plan and grocery checklist according to your request!" });
        
    } catch (err) {
        if (loadingBubble.parentNode) {
            container.removeChild(loadingBubble);
        }
        const errorBubble = document.createElement("div");
        errorBubble.className = "chat-bubble bot-bubble text-danger";
        errorBubble.style.fontSize = "12px";
        errorBubble.style.padding = "6px 10px";
        errorBubble.innerHTML = `<strong>🥗 Assistant:</strong> Adjustment failed: ${err.message || err}`;
        container.appendChild(errorBubble);
    }
    
    container.scrollTop = container.scrollHeight;
}

// -------------------------
// ADDITIONAL INTEGRATED UX FUNCTIONS
// -------------------------
let searchVoiceRecognitionInstance = null;
let activeListeningButtonId = null;

function toggleSearchVoice(inputId, buttonId) {
    const btn = document.getElementById(buttonId);
    const input = document.getElementById(inputId);

    if (activeListeningButtonId === buttonId) {
        if (searchVoiceRecognitionInstance) searchVoiceRecognitionInstance.stop();
        activeListeningButtonId = null;
        btn.innerHTML = "🎙️";
        btn.classList.remove("btn-primary");
        btn.classList.add("btn-secondary");
        return;
    }

    if (activeListeningButtonId) {
        const activeBtn = document.getElementById(activeListeningButtonId);
        if (activeBtn) {
            activeBtn.innerHTML = "🎙️";
            activeBtn.classList.remove("btn-primary");
            activeBtn.classList.add("btn-secondary");
        }
        if (searchVoiceRecognitionInstance) searchVoiceRecognitionInstance.stop();
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        alert("Speech Recognition API is not supported in this browser.");
        return;
    }

    searchVoiceRecognitionInstance = new SpeechRecognition();
    searchVoiceRecognitionInstance.continuous = false;
    searchVoiceRecognitionInstance.interimResults = false;
    searchVoiceRecognitionInstance.lang = "en-IN";

    searchVoiceRecognitionInstance.onstart = () => {
        activeListeningButtonId = buttonId;
        btn.innerHTML = "🛑";
        btn.classList.remove("btn-secondary");
        btn.classList.add("btn-primary");
        input.placeholder = "Listening... Speak now...";
    };

    searchVoiceRecognitionInstance.onerror = (e) => {
        console.error("Speech recognition error", e);
        activeListeningButtonId = null;
        btn.innerHTML = "🎙️";
        btn.classList.remove("btn-primary");
        btn.classList.add("btn-secondary");
        input.placeholder = "Speak or type search terms...";
    };

    searchVoiceRecognitionInstance.onend = () => {
        activeListeningButtonId = null;
        btn.innerHTML = "🎙️";
        btn.classList.remove("btn-primary");
        btn.classList.add("btn-secondary");
    };

    searchVoiceRecognitionInstance.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        input.value = transcript;
        
        // Auto trigger search or action based on which input is used
        if (inputId === 'im-search-input') {
            searchInstamart();
        } else if (inputId === 'food-search-input') {
            searchFoodRestaurants();
        } else if (inputId === 'dineout-search-input') {
            searchDineoutRestaurants();
        } else if (inputId === 'diet-chat-input') {
            sendDietChatMessage();
        } else if (inputId === 'chat-user-input') {
            sendAgentMessage();
        }
    };

    searchVoiceRecognitionInstance.start();
}

async function loadPreferences() {
    try {
        const response = await fetch("/api/v1/diet/preferences");
        if (response.ok) {
            const data = await response.json();
            if (data.success) {
                if (data.substitution_rules && data.substitution_rules.preference) {
                    document.getElementById("sub-pref-select").value = data.substitution_rules.preference;
                }
                if (data.dietary_profile && data.dietary_profile.diet_type) {
                    document.getElementById("diet-type-select").value = data.dietary_profile.diet_type;
                    document.getElementById("diet-calories-input").value = data.dietary_profile.calorie_goal || "2000 kcal";
                    document.getElementById("diet-restrictions-input").value = data.dietary_profile.restrictions || "";
                }
            }
        }
    } catch (err) {
        console.error("Error loading preferences:", err);
    }
}

async function saveSubstitutionPreferences() {
    const prefSelect = document.getElementById("sub-pref-select");
    const statusSpan = document.getElementById("sub-pref-status");
    
    statusSpan.style.display = "inline";
    statusSpan.textContent = "Saving preferences...";
    statusSpan.className = "text-info";

    try {
        const response = await fetch("/api/v1/diet/preferences/substitutions", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                rules: {
                    preference: prefSelect.value
                }
            })
        });
        
        if (response.ok) {
            statusSpan.textContent = "Preferences saved!";
            statusSpan.className = "text-info";
            setTimeout(() => { statusSpan.style.display = "none"; }, 2000);
        } else {
            statusSpan.textContent = "Failed to save.";
            statusSpan.className = "text-danger";
        }
    } catch (err) {
        statusSpan.textContent = "Error saving.";
        statusSpan.className = "text-danger";
    }
}

STATE.activeMealDetail = null;

async function openRecipeModal(mealName, mealType, day) {
    if (!mealName || mealName === 'N/A') return;
    
    STATE.activeMealDetail = { mealName, mealType, day };
    
    document.getElementById("recipe-modal-title").textContent = `${mealType} - ${mealName}`;
    document.getElementById("recipe-prep").textContent = "Loading...";
    document.getElementById("recipe-cook").textContent = "Loading...";
    document.getElementById("recipe-cals").textContent = "Loading...";
    document.getElementById("recipe-protein").textContent = "-";
    document.getElementById("recipe-carbs").textContent = "-";
    document.getElementById("recipe-fat").textContent = "-";
    document.getElementById("recipe-ingredients").innerHTML = "<li>Loading ingredients...</li>";
    document.getElementById("recipe-instructions").innerHTML = "<li>Loading instructions...</li>";
    document.getElementById("recipe-swaps-list").innerHTML = "";
    document.getElementById("btn-load-swaps").style.display = "block";
    
    document.getElementById("recipe-modal").style.display = "flex";
    
    try {
        const dietType = document.getElementById("diet-type-select").value;
        const calorieGoal = document.getElementById("diet-calories-input").value.trim();
        const restrictions = document.getElementById("diet-restrictions-input").value.trim();

        const response = await fetch("/api/v1/diet/meal-details", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                diet_type: dietType,
                calorie_goal: calorieGoal,
                restrictions: restrictions,
                meal_name: mealName
            })
        });
        
        if (response.ok) {
            const data = await response.json();
            if (data.success && data.details) {
                const det = data.details;
                document.getElementById("recipe-prep").textContent = det.prep_time || "10 mins";
                document.getElementById("recipe-cook").textContent = det.cook_time || "15 mins";
                document.getElementById("recipe-cals").textContent = `${det.calories || 300} kcal`;
                document.getElementById("recipe-protein").textContent = det.protein || "-";
                document.getElementById("recipe-carbs").textContent = det.carbs || "-";
                document.getElementById("recipe-fat").textContent = det.fat || "-";
                
                document.getElementById("recipe-ingredients").innerHTML = (det.ingredients || [])
                    .map(ing => `<li>${ing}</li>`).join("") || "<li>Refer to meal description</li>";
                    
                document.getElementById("recipe-instructions").innerHTML = (det.instructions || [])
                    .map(step => `<li>${step}</li>`).join("") || "<li>Prepare and serve.</li>";
            }
        }
    } catch (err) {
        console.error("Error fetching recipe details:", err);
    }
}

function closeRecipeModal() {
    document.getElementById("recipe-modal").style.display = "none";
}

async function loadMealSwaps() {
    if (!STATE.activeMealDetail) return;
    
    const { mealName, mealType, day } = STATE.activeMealDetail;
    const loader = document.getElementById("recipe-swaps-loading");
    const list = document.getElementById("recipe-swaps-list");
    const btn = document.getElementById("btn-load-swaps");
    
    loader.style.display = "block";
    list.innerHTML = "";
    btn.style.display = "none";
    
    try {
        const dietType = document.getElementById("diet-type-select").value;
        const calorieGoal = document.getElementById("diet-calories-input").value.trim();
        const restrictions = document.getElementById("diet-restrictions-input").value.trim();

        const response = await fetch("/api/v1/diet/swap-meal", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                diet_type: dietType,
                calorie_goal: calorieGoal,
                restrictions: restrictions,
                day: day,
                meal_type: mealType,
                current_meal: mealName
            })
        });
        
        if (response.ok) {
            const data = await response.json();
            if (data.success && data.alternatives) {
                list.innerHTML = data.alternatives.map((alt, idx) => `
                    <div style="display: flex; justify-content: space-between; align-items: center; background-color: #f4f5f7; padding: 10px; border-radius: 8px; border: 1px solid var(--border-glass); margin-top: 5px;">
                        <div style="font-size: 13px; font-weight: 500; color: var(--text-primary); flex-grow: 1; margin-right: 10px;">${alt}</div>
                        <button class="btn btn-sm btn-primary" onclick="executeMealSwap(\`${alt.replace(/"/g, '&quot;')}\`)">Choose</button>
                    </div>
                `).join("");
            }
        }
    } catch (err) {
        console.error("Error loading meal swaps:", err);
        list.innerHTML = `<p class="text-danger text-center">Failed to fetch swaps.</p>`;
    } finally {
        loader.style.display = "none";
    }
}

function executeMealSwap(newMealName) {
    if (!STATE.activeMealDetail || !STATE.dietWeeklyPlan) return;
    
    const { mealType, day } = STATE.activeMealDetail;
    const key = mealType.toLowerCase();
    
    STATE.dietWeeklyPlan[day][key] = newMealName;
    
    selectDietDay(day);
    closeRecipeModal();
    alert(`Swapped ${mealType} on ${day} to: "${newMealName}"`);
}

function updateMacroTracker() {
    const trackerRow = document.getElementById("diet-macro-tracker-row");
    if (!trackerRow) return;
    
    trackerRow.style.display = "flex";
    
    const calorieGoalInput = document.getElementById("diet-calories-input").value.trim();
    let targetCalories = parseInt(calorieGoalInput.replace(/[^0-9]/g, '')) || 2000;
    let targetProtein = Math.round(targetCalories / 16); 
    
    let selectedCalories = 0;
    let selectedProtein = 0;
    
    if (STATE.dietInstamartMatches) {
        STATE.dietInstamartMatches.forEach((item, idx) => {
            const chk = document.getElementById(`chk-diet-im-${idx}`);
            if (chk && chk.checked) {
                selectedCalories += (item.calories || 0) * (item.quantity || 1);
                selectedProtein += (item.protein || 0) * (item.quantity || 1);
            }
        });
    }
    
    const calPct = Math.min(100, Math.round((selectedCalories / targetCalories) * 100));
    const protPct = Math.min(100, Math.round((selectedProtein / targetProtein) * 100));
    
    document.getElementById("macro-calories-progress").style.width = `${calPct}%`;
    document.getElementById("macro-calories-text").textContent = `${selectedCalories} / ${targetCalories} kcal (${calPct}%)`;
    
    document.getElementById("macro-protein-progress").style.width = `${protPct}%`;
    document.getElementById("macro-protein-text").textContent = `${selectedProtein}g / ${targetProtein}g (${protPct}%)`;
}

