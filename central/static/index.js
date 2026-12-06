function escapeHtml(value) {
    if (value === null || value === undefined) {
        return "";
    }
    return String(value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function safeHref(url) {
    return /^https?:\/\//i.test(url || "") ? escapeHtml(url) : "#";
}

// e.g. 1718277963 -> "13/06/24 03:06p"
function formatLastSeen(timestampSeconds) {
    var d = new Date(timestampSeconds * 1000);
    var pad = (n) => String(n).padStart(2, "0");
    var hours12 = d.getHours() % 12 || 12;
    var ampm = d.getHours() >= 12 ? "p" : "a";
    return pad(d.getDate()) + "/" + pad(d.getMonth() + 1) + "/" + pad(d.getFullYear() % 100) +
        " " + pad(hours12) + ":" + pad(d.getMinutes()) + ampm;
}

// Shown in the per-row help popover. Static text, escaped once where it's embedded in the attribute.
var ACTIONS_HELP_CONTENT = "<p>The action buttons require pikiosk to be on the same network as the pi.</p>" +
    "<ul class='mb-0 ps-3'>" +
    "<li><strong>Refresh</strong> - F5 on the current page. Does not fetch new information from pikiosk</li>" +
    "<li><strong>Reload</strong> - Restart the pikiosk service running on the pi. Restarts the browser and fetches new information from pikiosk</li>" +
    "<li><strong>Reboot</strong> - Reboot the pi. Fetches new information from pikiosk on startup</li>" +
    "<li><strong>Update</strong> - Pulls the latest version of pikiosk onto the pi from git.</li>" +
    "<li><strong>Configure</strong> - Runs the ansible setup on the pi to apply recent pikiosk changes. Takes several minutes.</li>" +
    "<li><strong>Shutdown</strong> - Powers off the pi. It will need to be power-cycled to come back.</li>" +
    "<li><strong>Test Card On/Off</strong> - Switches the pi between its configured URL and a local test card image, without changing the configured URL.</li>" +
    "</ul>";

// Full-width child row content: versions, the help popover, the 8 action buttons and 3 admin buttons.
function buildActionsPanel(data) {
    var versionsHtml = "<div class='small'><strong>Versions</strong> &mdash; OS: " + escapeHtml(data.os) + " | Pikiosk: " + escapeHtml(data.version) + " | Hardware: " + escapeHtml(data.hardware) + "</div>";
    var helpButton = "<button type='button' class='btn btn-outline-info btn-sm rounded-circle help-popover' data-bs-toggle='popover' data-bs-trigger='hover focus' data-bs-html='true' data-bs-content='" + escapeHtml(ACTIONS_HELP_CONTENT) + "'>?</button>";
    var header = "<div class='d-flex justify-content-between align-items-center mb-2'>" + versionsHtml + helpButton + "</div>";
    var actionButtons = "<div class='mb-2 d-flex flex-wrap gap-1'>" +
        "<button type='button' class='btn btn-primary btn-sm refresh'>Refresh</button>" +
        "<button type='button' class='btn btn-warning btn-sm reload'>Reload</button>" +
        "<button type='button' class='btn btn-danger btn-sm reboot'>Reboot</button>" +
        "<button type='button' class='btn btn-info btn-sm gitpull'>Update</button>" +
        "<button type='button' class='btn btn-secondary btn-sm configure-pi'>Configure</button>" +
        "<button type='button' class='btn btn-dark btn-sm shutdown'>Shutdown</button>" +
        "<button type='button' class='btn btn-dark btn-sm testcard-on'>Test Card On</button>" +
        "<button type='button' class='btn btn-outline-dark btn-sm testcard-off'>Test Card Off</button>" +
        "</div>";
    var adminButtons = "<div class='d-flex flex-wrap gap-1'>" +
        "<button type='button' class='btn btn-success btn-sm edit-entry'>Edit</button>" +
        "<button type='button' class='btn btn-danger btn-sm delete-entry'>Delete</button>" +
        "<button type='button' class='btn btn-outline-danger btn-sm forget-entry'>Forget</button>" +
        "</div>";
    return "<div class='card card-body'>" + header + actionButtons + adminButtons + "</div>";
}

var FREQUENCIES = ["23.976", "24", "25", "29.97", "30", "50", "59.94", "60"];
var DEFAULT_FREQUENCY = "59.94";

$(function() {
    $('.frequency-select').each(function() {
        var select = $(this);
        FREQUENCIES.forEach(function(freq) {
            var option = new Option(freq + " Hz", freq);
            option.defaultSelected = freq === DEFAULT_FREQUENCY;
            select.append(option);
        });
    });
});

function setFrequency(select, value) {
    value = (value === null || value === undefined || value === "") ? DEFAULT_FREQUENCY : String(value);
    if (select.find("option").filter(function() { return this.value === value; }).length === 0) {
        select.append(new Option(value + " Hz", value));
    }
    select.val(value);
}

$(document).on('click', '.add', function(){
    // Clear the form and show the modal
    $('#addForm')[0].reset();
    $('#addModal').modal('show');
});

$(document).on('click', '#saveAdd', function(){
    var table = $('#testtable').DataTable();
    
    // Get form data
    var formData = {
        mac: $('#addMac').val().trim(),
        name: $('#addName').val().trim(),
        url: $('#addUrl').val().trim(),
        rotation: $('#addRotation').val(),
        zoom: $('#addZoom').val(),
        frequency: $('#addFrequency').val()
    };
    
    // Validate required fields
    if (!formData.mac || !formData.name || !formData.url) {
        alert("Please fill in all required fields");
        return;
    }
    
    // Validate MAC address format (basic validation)
    var macPattern = /^([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})$/;
    if (!macPattern.test(formData.mac)) {
        alert("Please enter a valid MAC address (XX:XX:XX:XX:XX:XX)");
        return;
    }
    
    // Disable the save button to prevent double submission
    $('#saveAdd').prop('disabled', true).text('Adding...');
    
    // Add via AJAX
    $.ajax({
        url: "update",
        type: "GET",
        data: formData,
        success: function(result){
            // Hide the modal
            $('#addModal').modal('hide');
            // Reload the DataTable
            table.ajax.reload();
            console.log("Pi added successfully");
            // Show success message
            alert("Pi added successfully!");
        },
        error: function(result){
            var errorMsg = "Error adding Pi";
            try {
                var response = JSON.parse(result.responseText);
                if (response.error) {
                    errorMsg += ": " + response.error;
                }
            } catch(e) {
                errorMsg += ": " + result.responseText;
            }
            alert(errorMsg);
        },
        complete: function() {
            // Re-enable the save button
            $('#saveAdd').prop('disabled', false).text('Add Pi');
        }
    });
});

$(document).on('click', '.refresh', function(){ 
    var table = $('#testtable').DataTable();
    var row = table.row($(this).closest('tr'));
    var data = row.data();
    var mac = data.mac;
    
    $.ajax({
        url: "refresh",
        type: "GET",
        data: {
            mac: mac,
        },
        success: function(result){
            console.log("Refreshed");
        },
        error: function(result){
            console.log("Error refreshing");
        }
    });
});


$(document).on('click', '.reload', function(){ 
    var table = $('#testtable').DataTable();
    var row = table.row($(this).closest('tr'));
    var data = row.data();
    var mac = data.mac;
    
    $.ajax({
        url: "reload",
        type: "GET",
        data: {
            mac: mac,
        },
        success: function(result){
            console.log("Reloaded");
        },
        error: function(result){
            console.log("Error reloading");
        }
    });
});


$(document).on('click', '.reboot', function(){ 
    var table = $('#testtable').DataTable();
    var row = table.row($(this).closest('tr'));
    var data = row.data();
    var mac = data.mac;
    
    $.ajax({
        url: "reboot",
        type: "GET",
        data: {
            mac: mac,
        },
        success: function(result){
            console.log("Rebooted");
        },
        error: function(result){
            console.log("Error rebooting");
        }
    });
});


$(document).on('click', '.gitpull', function(){ 
    var table = $('#testtable').DataTable();
    var row = table.row($(this).closest('tr'));
    var data = row.data();
    var mac = data.mac;
    
    $.ajax({
        url: "gitpull",
        type: "GET",
        data: {
            mac: mac,
        },
        success: function(result){
            console.log("Updating");
        },
        error: function(result){
            console.log("Error updating");
        }
    });
});

$(document).on('click', '.configure-pi', function(){
    var table = $('#testtable').DataTable();
    var data = table.row($(this).closest('tr')).data();

    if (!confirm("Run configure (ansible) on " + (data.name || data.mac) + "? This takes several minutes.")) {
        return;
    }

    $.ajax({
        url: "configure",
        type: "GET",
        data: {
            mac: data.mac,
        },
        success: function(result){
            console.log("Configure started");
        },
        error: function(result){
            alert("Error starting configure: " + result.responseText);
        }
    });
});

$(document).on('click', '.shutdown', function(){
    var table = $('#testtable').DataTable();
    var data = table.row($(this).closest('tr')).data();

    if (!confirm("Shut down " + (data.name || data.mac) + "? It will need to be power-cycled to come back.")) {
        return;
    }

    $.ajax({
        url: "shutdown",
        type: "GET",
        data: {
            mac: data.mac,
        },
        success: function(result){
            console.log("Shutting down");
        },
        error: function(result){
            alert("Error shutting down: " + result.responseText);
        }
    });
});

$(document).on('click', '.testcard-on', function(){
    var table = $('#testtable').DataTable();
    var data = table.row($(this).closest('tr')).data();

    $.ajax({
        url: "testcard",
        type: "GET",
        data: {
            mac: data.mac,
            state: "on",
        },
        success: function(result){
            console.log("Test card on");
        },
        error: function(result){
            alert("Error enabling test card: " + result.responseText);
        }
    });
});

$(document).on('click', '.testcard-off', function(){
    var table = $('#testtable').DataTable();
    var data = table.row($(this).closest('tr')).data();

    $.ajax({
        url: "testcard",
        type: "GET",
        data: {
            mac: data.mac,
            state: "off",
        },
        success: function(result){
            console.log("Test card off");
        },
        error: function(result){
            alert("Error disabling test card: " + result.responseText);
        }
    });
});

$(document).on('click', '#testcardAllOn', function(){
    if (!confirm("Turn on the test card for ALL pis?")) {
        return;
    }
    $.ajax({
        url: "testcardall",
        type: "GET",
        data: {
            state: "on",
        },
        error: function(result){
            alert("Error turning on test card for all pis: " + result.responseText);
        }
    });
});

$(document).on('click', '#testcardAllOff', function(){
    if (!confirm("Turn off the test card for ALL pis?")) {
        return;
    }
    $.ajax({
        url: "testcardall",
        type: "GET",
        data: {
            state: "off",
        },
        error: function(result){
            alert("Error turning off test card for all pis: " + result.responseText);
        }
    });
});

$(document).on('click', '.edit-entry', function(){
    var table = $('#testtable').DataTable();
    var row = table.row($(this).closest('tr'));
    var data = row.data();
    
    // Populate modal with current data
    $('#editMac').val(data.mac);
    $('#editName').val(data.name || "");
    $('#editUrl').val(data.url || "");
    $('#editRotation').val(data.rotation || "0");
    $('#editZoom').val(data.zoom || "1");
    setFrequency($('#editFrequency'), data.frequency);

    // Show the modal
    $('#editModal').modal('show');
});

$(document).on('click', '#saveEdit', function(){
    var table = $('#testtable').DataTable();
    
    // Get form data
    var formData = {
        originalmac: $('#editMac').val(),
        mac: $('#editMac').val(), // Keep the same MAC
        name: $('#editName').val().trim(),
        url: $('#editUrl').val().trim(),
        rotation: $('#editRotation').val(),
        zoom: $('#editZoom').val(),
        frequency: $('#editFrequency').val()
    };
    
    // Validate required fields
    if (!formData.name || !formData.url) {
        alert("Please fill in all required fields");
        return;
    }
    
    // Disable the save button to prevent double submission
    $('#saveEdit').prop('disabled', true).text('Saving...');
    
    // Update via AJAX
    $.ajax({
        url: "update",
        type: "GET",
        data: formData,
        success: function(result){
            // Hide the modal
            $('#editModal').modal('hide');
            // Reload the DataTable
            table.ajax.reload();
            console.log("Pi updated successfully");
            // Show success message
            alert("Pi updated successfully!");
        },
        error: function(result){
            var errorMsg = "Error updating Pi";
            try {
                var response = JSON.parse(result.responseText);
                if (response.error) {
                    errorMsg += ": " + response.error;
                }
            } catch(e) {
                errorMsg += ": " + result.responseText;
            }
            alert(errorMsg);
        },
        complete: function() {
            // Re-enable the save button
            $('#saveEdit').prop('disabled', false).text('Save Changes');
        }
    });
});

$(document).on('click', '.delete-entry', function(){ 
    var table = $('#testtable').DataTable();
    var row = table.row($(this).closest('tr'));
    var data = row.data();
    
    // Confirm deletion
    if (!confirm("Are you sure you want to delete the configuration for " + (data.name || data.mac) + "?")) {
        return;
    }
    
    $.ajax({
        url: "delete",
        type: "GET",
        data: {
            mac: data.mac,
        },
        success: function(result){
            // Reload the DataTable
            table.ajax.reload();
            console.log("Pi configuration deleted successfully");
        },
        error: function(result){
            alert("Error deleting Pi: " + result.responseText);
        }
    });
});
$(document).on('click', '.row-toggle', function(){
    var btn = $(this);
    var table = $('#testtable').DataTable();
    var tr = btn.closest('tr');
    var row = table.row(tr);

    if (row.child.isShown()) {
        row.child.hide();
        tr.removeClass('shown');
        btn.attr('aria-expanded', 'false');
    } else {
        row.child(buildActionsPanel(row.data())).show();
        tr.addClass('shown');
        btn.attr('aria-expanded', 'true');
        // Child rows aren't covered by drawCallback, so init their popover here.
        $('[data-bs-toggle="popover"]', row.child()).popover();
    }
});

$(document).on('click', '#expandAllActions', function(){
    var table = $('#testtable').DataTable();
    table.rows().every(function(){
        if (!this.child.isShown()) {
            this.child(buildActionsPanel(this.data())).show();
            $(this.node()).addClass('shown').find('.row-toggle').attr('aria-expanded', 'true');
            $('[data-bs-toggle="popover"]', this.child()).popover();
        }
    });
});

$(document).on('click', '#collapseAllActions', function(){
    var table = $('#testtable').DataTable();
    table.rows().every(function(){
        if (this.child.isShown()) {
            this.child.hide();
            $(this.node()).removeClass('shown').find('.row-toggle').attr('aria-expanded', 'false');
        }
    });
});

$(document).on('click', '.forget-entry', function(){
    var table = $('#testtable').DataTable();
    var row = table.row($(this).closest('tr'));
    var data = row.data();

    if (!confirm("Forget " + (data.name || data.mac) + " entirely? It will reappear as unconfigured next time it checks in.")) {
        return;
    }

    $.ajax({
        url: "forget",
        type: "GET",
        data: {
            mac: data.mac,
        },
        success: function(result){
            table.ajax.reload();
        },
        error: function(result){
            alert("Error forgetting Pi: " + result.responseText);
        }
    });
});
