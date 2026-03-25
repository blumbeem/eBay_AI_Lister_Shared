// Show Certification dropdown only for coin/bullion categories
function toggleCertificationVisibility() {
    const catId = (document.getElementById('editCategory')?.value || '').trim();
    const certGroup = document.getElementById('certificationGroup');
    if (certGroup) {
        certGroup.style.display = (catId.startsWith('39') || catId.startsWith('1111')) ? '' : 'none';
    }
}
document.addEventListener('DOMContentLoaded', () => {
    const catInput = document.getElementById('editCategory');
    if (catInput) catInput.addEventListener('input', toggleCertificationVisibility);
});

const video = document.getElementById('videoElement');
const canvas = document.getElementById('canvas');
const startCameraBtn = document.getElementById('startCameraBtn');
const cameraContainer = document.getElementById('cameraContainer');
const captureBtn = document.getElementById('captureBtn');
const flipCameraBtn = document.getElementById('flipCameraBtn');
const uploadFileBtnMain = document.getElementById('uploadFileBtnMain');
const fileInput = document.getElementById('fileInput');
const gallery = document.getElementById('gallery');
const submitBtn = document.getElementById('submitBtn');
const uploadForm = document.getElementById('uploadForm');
const statusMsg = document.getElementById('statusMsg');
const submitText = document.getElementById('submitText');
const submitLoader = document.getElementById('submitLoader');

const reviewSection = document.getElementById('reviewSection');
const reviewData = document.getElementById('reviewData');
const publishBtn = document.getElementById('publishBtn');
const publishText = document.getElementById('publishText');
const publishLoader = document.getElementById('publishLoader');
const publishStatusMsg = document.getElementById('publishStatusMsg');

let currentStream = null;
let facingMode = "environment";
let capturedImages = [];
let currentGeminiData = null;
let currentEpsUrls = [];
let html5QrcodeScanner = null;
let scannedBarcode = null;

function showStatus(message, type) {
    statusMsg.textContent = message;
    statusMsg.className = `status-msg status-${type}`;
}

function addImageToGallery(file) {
    capturedImages.push(file);
    const imgUrl = URL.createObjectURL(file);

    const wrapper = document.createElement('div');
    wrapper.style.position = 'relative';
    wrapper.style.flexShrink = '0';

    const imgEl = document.createElement('img');
    imgEl.src = imgUrl;
    imgEl.className = 'gallery-item';
    wrapper.appendChild(imgEl);

    // Power Seller feature: show which one is sent to Gemini
    if (capturedImages.length === 1) {
        const badge = document.createElement('div');
        badge.textContent = 'Primary Context';
        badge.style.position = 'absolute';
        badge.style.bottom = '2px';
        badge.style.left = '2px';
        badge.style.right = '2px';
        badge.style.background = 'var(--primary)';
        badge.style.color = 'white';
        badge.style.fontSize = '0.55rem';
        badge.style.fontWeight = 'bold';
        badge.style.textAlign = 'center';
        badge.style.borderRadius = '0.2rem';
        badge.style.padding = '0.1rem';
        badge.style.pointerEvents = 'none';
        wrapper.appendChild(badge);
    }

    // Quick remove button
    const removeBtn = document.createElement('div');
    removeBtn.innerHTML = '&times;';
    removeBtn.style.position = 'absolute';
    removeBtn.style.top = '-6px';
    removeBtn.style.right = '-6px';
    removeBtn.style.background = 'var(--error)';
    removeBtn.style.color = 'white';
    removeBtn.style.borderRadius = '50%';
    removeBtn.style.width = '20px';
    removeBtn.style.height = '20px';
    removeBtn.style.display = 'flex';
    removeBtn.style.alignItems = 'center';
    removeBtn.style.justifyContent = 'center';
    removeBtn.style.cursor = 'pointer';
    removeBtn.style.fontSize = '0.9rem';
    removeBtn.style.boxShadow = '0 2px 4px rgba(0,0,0,0.5)';
    removeBtn.onclick = () => {
        const index = capturedImages.indexOf(file);
        if (index > -1) {
            capturedImages.splice(index, 1);
            wrapper.remove();
            // In a real app we'd re-trigger the primary badge, but this works for fast deleting.
        }
    };
    wrapper.appendChild(removeBtn);

    gallery.appendChild(wrapper);
    gallery.scrollLeft = gallery.scrollWidth;
}

async function initCamera() {
    cameraContainer.style.display = "block";
    startCameraBtn.style.display = "none";

    if (currentStream) {
        currentStream.getTracks().forEach(track => track.stop());
    }

    try {
        const constraints = {
            video: {
                facingMode: facingMode,
                width: { ideal: 1080 },
                height: { ideal: 1920 }
            },
            audio: false
        };
        currentStream = await navigator.mediaDevices.getUserMedia(constraints);
        video.srcObject = currentStream;
    } catch (err) {
        console.error("Error accessing camera:", err);
        showStatus("Unable to access camera. Please ensure permissions are granted.", "error");
    }
}

const scanBarcodeBtn = document.getElementById('scanBarcodeBtn');
const barcodeReader = document.getElementById('barcodeReader');
const barcodeResult = document.getElementById('barcodeResult');

scanBarcodeBtn.addEventListener('click', () => {
    // Stop regular camera if running
    if (currentStream) {
        currentStream.getTracks().forEach(track => track.stop());
        currentStream = null;
        cameraContainer.style.display = "none";
        startCameraBtn.style.display = "flex";
    }

    barcodeReader.style.display = "block";
    scanBarcodeBtn.style.display = "none";
    barcodeResult.style.display = "none";
    scannedBarcode = null;

    html5QrcodeScanner = new Html5Qrcode("barcodeReader");
    const config = { fps: 10, qrbox: { width: 250, height: 250 } };

    html5QrcodeScanner.start(
        { facingMode: "environment" },
        config,
        (decodedText, decodedResult) => {
            // Success
            html5QrcodeScanner.stop().then(() => {
                barcodeReader.style.display = "none";
                scanBarcodeBtn.style.display = "flex";
                barcodeResult.style.display = "block";
                barcodeResult.innerHTML = `<strong>Barcode Scanned:</strong> ${decodedText}`;
                scannedBarcode = decodedText;
            });
        },
        (errorMessage) => {
            // parse error, ignore
        }
    ).catch((err) => {
        showStatus("Error accessing camera for barcode scanning.", "error");
        console.error(err);
        barcodeReader.style.display = "none";
        scanBarcodeBtn.style.display = "flex";
    });
});

flipCameraBtn.addEventListener('click', () => {
    facingMode = facingMode === "user" ? "environment" : "user";
    initCamera();
});

captureBtn.addEventListener('click', () => {
    if (!currentStream) return;

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');

    if (facingMode === "user") {
        ctx.translate(canvas.width, 0);
        ctx.scale(-1, 1);
    }

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob((blob) => {
        if (!blob) return;
        const file = new File([blob], `capture_${Date.now()}.jpg`, { type: 'image/jpeg' });
        addImageToGallery(file);
    }, 'image/jpeg', 1.0);

    video.style.opacity = '0.5';
    setTimeout(() => video.style.opacity = '1', 150);
});

uploadFileBtnMain.addEventListener('click', () => {
    fileInput.click();
});

fileInput.addEventListener('change', (e) => {
    const files = e.target.files;
    if (!files.length) return;

    for (let i = 0; i < files.length; i++) {
        addImageToGallery(files[i]);
    }

    // Reset input so the same files can be selected again if needed
    fileInput.value = '';
});

uploadForm.addEventListener('submit', async (e) => {
    e.preventDefault();

    const notes = document.getElementById('notes').value;

    if (capturedImages.length === 0 && !notes.trim()) {
        showStatus("Please capture an image or enter a description first.", "error");
        return;
    }

    submitBtn.disabled = true;
    submitText.style.display = "none";
    submitLoader.style.display = "inline-block";
    statusMsg.className = "status-msg";

    const formData = new FormData();

    let combinedNotes = notes;
    if (scannedBarcode) {
        // Append the barcode to notes so Gemini has context
        combinedNotes = `[BARCODE SCANNED: ${scannedBarcode}]\n${notes}`;
    }

    if (combinedNotes) formData.append('notes', combinedNotes);

    if (capturedImages.length > 0) {
        capturedImages.forEach((file) => {
            formData.append('images', file);
        });
    } else {
        // Append a dummy text file to bypass FastAPI's strict List[UploadFile] length requirement
        const dummyBlob = new Blob(["dummy"], { type: 'text/plain' });
        formData.append('images', new File([dummyBlob], "dummy.txt"));
    }

    try {
        const response = await fetch('upload', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (response.ok) {
            showStatus("Images analyzed successfully!", "success");
            currentGeminiData = data.gemini_data;
            currentEpsUrls = data.eps_urls || [];

            // Show fallback image if available
            const fallbackImgContainer = document.getElementById('fallbackImageContainer');
            const fallbackImgPreview = document.getElementById('fallbackImagePreview');

            if (data.fallback_image_url) {
                fallbackImgPreview.src = data.fallback_image_url;
                fallbackImgContainer.style.display = 'flex';
            } else {
                fallbackImgContainer.style.display = 'none';
            }

            // Populate the new editable form instead of a generic JSON dump
            document.getElementById('editTitle').value = currentGeminiData.title || "";
            document.getElementById('editCategory').value = currentGeminiData.categoryId || "";
            toggleCertificationVisibility();

            if (currentGeminiData.condition) {
                const condSelect = document.getElementById('editCondition');
                // Convert common AI output string to our standard value, or just set it
                const optionExists = Array.from(condSelect.options).some(opt => opt.value === currentGeminiData.condition);
                if (optionExists) {
                    condSelect.value = currentGeminiData.condition;
                } else if (currentGeminiData.condition.startsWith('USED_')) {
                    condSelect.value = 'USED_EXCELLENT';
                }
            }

            // Clean up price string to just be a number if Gemini included $
            let priceVal = currentGeminiData.price || "";
            if (typeof priceVal === 'string') priceVal = priceVal.replace(/[^0-9.]/g, '');
            document.getElementById('editPrice').value = priceVal;

            document.getElementById('editDescription').value = currentGeminiData.description || "";

            reviewSection.style.display = "block";
            reviewSection.scrollIntoView({ behavior: 'smooth' });
        } else {
            showStatus(data.detail || "Upload failed.", "error");
        }
    } catch (err) {
        console.error(err);
        showStatus("Network error occurred.", "error");
    } finally {
        submitBtn.disabled = false;
        submitText.style.display = "inline";
        submitLoader.style.display = "none";
    }
});

// --- Listing Image Upload in Review Section ---
const listingImageInput = document.getElementById('listingImageInput');
const listingImageGallery = document.getElementById('listingImageGallery');
const addListingImageBtn = document.getElementById('addListingImageBtn');
let listingImageFiles = [];

addListingImageBtn.addEventListener('click', () => {
    listingImageInput.click();
});

listingImageInput.addEventListener('change', (e) => {
    const files = e.target.files;
    if (!files.length) return;
    for (let i = 0; i < files.length; i++) {
        addListingImage(files[i]);
    }
    listingImageInput.value = '';
});

function addListingImage(file) {
    listingImageFiles.push(file);
    const imgUrl = URL.createObjectURL(file);

    const wrapper = document.createElement('div');
    wrapper.style.position = 'relative';
    wrapper.style.flexShrink = '0';

    const imgEl = document.createElement('img');
    imgEl.src = imgUrl;
    imgEl.className = 'gallery-item';
    wrapper.appendChild(imgEl);

    if (listingImageFiles.length === 1) {
        const badge = document.createElement('div');
        badge.textContent = 'Primary';
        badge.style.position = 'absolute';
        badge.style.bottom = '2px';
        badge.style.left = '2px';
        badge.style.right = '2px';
        badge.style.background = 'var(--success)';
        badge.style.color = 'white';
        badge.style.fontSize = '0.55rem';
        badge.style.fontWeight = 'bold';
        badge.style.textAlign = 'center';
        badge.style.borderRadius = '0.2rem';
        badge.style.padding = '0.1rem';
        badge.style.pointerEvents = 'none';
        wrapper.appendChild(badge);
    }

    const removeBtn = document.createElement('div');
    removeBtn.innerHTML = '&times;';
    removeBtn.style.cssText = 'position:absolute;top:-6px;right:-6px;background:var(--error);color:white;border-radius:50%;width:20px;height:20px;display:flex;align-items:center;justify-content:center;cursor:pointer;font-size:0.9rem;box-shadow:0 2px 4px rgba(0,0,0,0.5)';
    removeBtn.onclick = () => {
        const index = listingImageFiles.indexOf(file);
        if (index > -1) {
            listingImageFiles.splice(index, 1);
            wrapper.remove();
        }
    };
    wrapper.appendChild(removeBtn);

    listingImageGallery.appendChild(wrapper);
    listingImageGallery.scrollLeft = listingImageGallery.scrollWidth;
}

publishBtn.addEventListener('click', async () => {
    if (!currentGeminiData) return;

    publishBtn.disabled = true;
    publishText.style.display = "none";
    publishLoader.style.display = "inline-block";
    publishStatusMsg.className = "status-msg";

    try {
        let finalImageUrls = currentEpsUrls;

        // Upload any manually added listing images to EPS first
        if (listingImageFiles.length > 0) {
            const imgFormData = new FormData();
            listingImageFiles.forEach(f => imgFormData.append('images', f));
            try {
                const epsResp = await fetch('upload-images', { method: 'POST', body: imgFormData });
                const epsData = await epsResp.json();
                if (epsData.eps_urls && epsData.eps_urls.length > 0) {
                    finalImageUrls = [...finalImageUrls, ...epsData.eps_urls];
                }
            } catch (err) {
                console.error('Error uploading listing images to EPS:', err);
            }
        }

        const fallbackSrc = document.getElementById('fallbackImagePreview').src;
        if (finalImageUrls.length === 0 && fallbackSrc && fallbackSrc !== "" && fallbackSrc !== window.location.href) {
            finalImageUrls = [fallbackSrc];
        }

        // OVERRIDE the gemini data with whatever the user changed in the input fields!
        const finalData = {
            ...currentGeminiData,
            title: document.getElementById('editTitle').value,
            categoryId: document.getElementById('editCategory').value,
            price: document.getElementById('editPrice').value,
            description: document.getElementById('editDescription').value,
        };

        // Grab custom form inputs
        const format = document.getElementById('editFormat').value;
        const condition = document.getElementById('editCondition').value;
        const certification = document.getElementById('editCertification').value;
        const fulfillmentId = document.getElementById('editFulfillmentPolicy').value;
        const returnId = document.getElementById('editReturnPolicy').value;
        const shipping = document.getElementById('editShipping').value;
        const weightLbs = document.getElementById('editWeightLbs').value || 0;
        const weightOz = document.getElementById('editWeightOz').value || 0;
        const dimL = document.getElementById('editDimL').value || 1;
        const dimW = document.getElementById('editDimW').value || 1;
        const dimH = document.getElementById('editDimH').value || 1;

        const publishResponse = await fetch('publish-ebay', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                gemini_data: finalData,
                image_urls: finalImageUrls,
                format: format,
                shipping_cost: shipping,
                weight_lbs: parseInt(weightLbs),
                weight_oz: parseInt(weightOz),
                dim_l: parseInt(dimL),
                dim_w: parseInt(dimW),
                dim_h: parseInt(dimH),
                fulfillment_policy_id: fulfillmentId,
                return_policy_id: returnId,
                condition: condition,
                certification: certification
            })
        });

        const publishResult = await publishResponse.json();

        if (publishResponse.ok) {
            publishStatusMsg.innerHTML = `&#127881; Successfully published to eBay! View your active listing here: <br><br> <a href="https://www.ebay.com/itm/${publishResult.ebay_listing_id}" target="_blank" style="color: #4da6ff; text-decoration: underline; font-weight: bold; font-size: 1.1rem;">eBay Item: ${publishResult.ebay_listing_id}</a>`;
            publishStatusMsg.className = "status-msg status-success";

            document.getElementById('resetBtn').style.display = "block";
            publishBtn.style.display = "none";
        } else {
            // Show the actual eBay API error so the user can fix and retry
            let errorDetail = publishResult.detail || "Unknown error";
            try {
                const parsed = JSON.parse(errorDetail.split(': ').slice(1).join(': '));
                if (parsed.errors && parsed.errors[0]) {
                    errorDetail = parsed.errors[0].message;
                }
            } catch (_) {}
            publishStatusMsg.textContent = `Publish failed: ${errorDetail}`;
            publishStatusMsg.className = "status-msg status-error";
        }
    } catch (err) {
        console.error(err);
        publishStatusMsg.textContent = "Network error during publish.";
        publishStatusMsg.className = "status-msg status-error";
    } finally {
        publishBtn.disabled = false;
        publishText.style.display = "inline";
        publishLoader.style.display = "none";
    }
});

document.getElementById('resetBtn').addEventListener('click', () => {
    capturedImages = [];
    gallery.innerHTML = '';
    document.getElementById('notes').value = '';
    scannedBarcode = null;
    currentGeminiData = null;
    currentEpsUrls = [];

    listingImageFiles = [];
    listingImageGallery.innerHTML = '';

    reviewSection.style.display = 'none';
    publishStatusMsg.style.display = 'none';

    document.getElementById('resetBtn').style.display = 'none';
    publishBtn.style.display = 'block';

    document.getElementById('barcodeResult').style.display = 'none';
    document.getElementById('barcodeResult').innerHTML = '';

    statusMsg.style.display = 'none';

    window.scrollTo({ top: 0, behavior: 'smooth' });
});

document.getElementById('fetchPoliciesBtn').addEventListener('click', async () => {
    const policyList = document.getElementById('policyList');
    const content = document.getElementById('policyListContent');
    const btn = document.getElementById('fetchPoliciesBtn');

    btn.disabled = true;
    btn.textContent = 'Loading...';

    try {
        const resp = await fetch('ebay-policies');
        const data = await resp.json();

        if (data.status === 'success') {
            policyList.style.display = 'block';
            content.innerHTML = '';

            // Fulfillment
            if (data.policies.fulfillment.length > 0) {
                const h = document.createElement('div');
                h.innerHTML = '<strong>Fulfillment:</strong>';
                h.style.marginTop = '0.5rem';
                content.appendChild(h);
                data.policies.fulfillment.forEach(p => {
                    const row = document.createElement('div');
                    row.style.display = 'flex';
                    row.style.justifyContent = 'space-between';
                    row.style.padding = '2px 0';
                    row.innerHTML = `<span>${p.name}:</span> <span style="font-family:monospace; color:#4da6ff; cursor:copy;" onclick="document.getElementById('editFulfillmentPolicy').value='${p.fulfillmentPolicyId}'">${p.fulfillmentPolicyId}</span>`;
                    content.appendChild(row);
                });
            }

            // Return
            if (data.policies.return.length > 0) {
                const h = document.createElement('div');
                h.innerHTML = '<strong>Return:</strong>';
                h.style.marginTop = '0.5rem';
                content.appendChild(h);
                data.policies.return.forEach(p => {
                    const row = document.createElement('div');
                    row.style.display = 'flex';
                    row.style.justifyContent = 'space-between';
                    row.style.padding = '2px 0';
                    row.innerHTML = `<span>${p.name}:</span> <span style="font-family:monospace; color:#4da6ff; cursor:copy;" onclick="document.getElementById('editReturnPolicy').value='${p.returnPolicyId}'">${p.returnPolicyId}</span>`;
                    content.appendChild(row);
                });
            }
        } else {
            alert("Please login with eBay first to load your policies.");
        }
    } catch (err) {
        console.error(err);
        alert("Failed to load policies. Check server logs.");
    } finally {
        btn.disabled = false;
        btn.textContent = 'Load from eBay';
    }
});

startCameraBtn.addEventListener('click', initCamera);
