
"""CrowdIntelligence - Live Camera Intelligence."""

from io import BytesIO
import os
import tempfile

import streamlit as st
import plotly.graph_objects as go
from PIL import Image

from crowd.simulator import DEFAULT_SEED, simulate_history
from crowd.detector import detect_people
from crowd.video_detector import process_video
from crowd.congestion import analyse_congestion


@st.cache_data(show_spinner=False)
def get_camera_data():
    """Generate simulated camera intelligence data."""
    return simulate_history(end_tick=108, seed=DEFAULT_SEED)


def get_status(occupancy):
    """Return an occupancy status using project thresholds."""
    if occupancy >= 90:
        return "CRITICAL"
    if occupancy >= 75:
        return "CROWDED"
    if occupancy >= 60:
        return "BUSY"
    return "NORMAL"


def render():
    """Render the Live Camera Intelligence page."""

    st.title("Live Camera Intelligence")
    st.caption(
        "Camera monitoring · Crowd estimation · Movement intelligence"
    )

    history = get_camera_data()

    if history.empty:
        st.error("Camera simulation data is unavailable.")
        return

    zone_names = sorted(history["zone_name"].unique().tolist())

    selected_zone = st.selectbox(
        "Select camera zone",
        zone_names,
        key="camera_selected_zone",
    )

    zone_data = history[
        history["zone_name"] == selected_zone
    ].sort_values("tick")

    if zone_data.empty:
        st.warning("No data available for this camera zone.")
        return

    latest = zone_data.iloc[-1]

    population = int(latest["population"])
    capacity = int(latest["capacity"])
    entering = int(latest["entering"])
    leaving = int(latest["leaving"])
    speed = float(latest["speed"])

    occupancy = (
        (population / capacity) * 100 if capacity > 0 else 0
    )

    status = get_status(occupancy)

    st.divider()

    # Camera status
    st.subheader("Camera status")

    status_col, zone_col, feed_col = st.columns(3)

    with status_col:
        st.success("SIMULATED FEED ACTIVE")

    with zone_col:
        st.info(f"MONITORING: {selected_zone}")

    with feed_col:
        st.warning("REAL CAMERA: NOT CONNECTED")

    # Simulated camera preview
    st.subheader("Camera feed preview")

    st.markdown(
        """
        <div style="
            background: linear-gradient(145deg, #101d31, #07101e);
            border: 1px solid #263b55;
            border-radius: 12px;
            padding: 38px 20px;
            text-align: center;
            min-height: 190px;
        ">
            <div style="font-size: 42px;">📹</div>
            <div style="
                color: #22D3EE;
                font-size: 17px;
                font-weight: 700;
                margin-top: 12px;
            ">
                SIMULATED CAMERA VIEW
            </div>
            <div style="
                color: #8FA3BF;
                font-size: 13px;
                margin-top: 8px;
            ">
                Live CCTV integration will be added in a later development stage.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption(
        "The camera preview above is simulated. Uploaded images and "
        "videos below are analysed using the actual YOLO detection model."
    )

    st.divider()

    # YOLO image analysis
    st.subheader("YOLO image analysis")

    st.write(
        "Upload a crowd image to detect and count visible people "
        "using the YOLO11n computer-vision model."
    )

    uploaded_image = st.file_uploader(
        "Upload a crowd image",
        type=["jpg", "jpeg", "png"],
        key="crowd_image_upload",
        help="Supported formats: JPG, JPEG and PNG.",
    )

    if uploaded_image is not None:

        image_bytes = uploaded_image.getvalue()

        confidence = st.slider(
            "Detection confidence",
            min_value=0.10,
            max_value=0.90,
            value=0.25,
            step=0.05,
            help=(
                "Higher confidence values reduce weaker detections, "
                "but may miss some people."
            ),
            key="yolo_confidence",
        )

        image_camera_capacity = st.number_input(
            "Estimated capacity of this image's monitored area",
            min_value=1,
            max_value=10000,
            value=50,
            step=1,
            help=(
                "Set the approximate number of people that can occupy "
                "the area visible in this image. The default is only "
                "a placeholder and must be calibrated for the actual area."
            ),
            key="image_congestion_capacity",
        )

        if st.button(
            "Analyse image with YOLO",
            type="primary",
            key="analyse_crowd_image",
        ):
            try:
                with st.spinner(
                    "YOLO is detecting people in your image..."
                ):
                    image = Image.open(
                        BytesIO(image_bytes)
                    ).convert("RGB")

                    result = detect_people(
                        image,
                        confidence=confidence,
                    )

                    st.session_state["yolo_image_result"] = {
                        "image_bytes": image_bytes,
                        "result": result,
                        "filename": uploaded_image.name,
                    }

            except Exception as error:
                st.error(f"Image analysis failed: {error}")

        saved_analysis = st.session_state.get(
            "yolo_image_result"
        )

        if (
            saved_analysis is not None
            and saved_analysis["image_bytes"] == image_bytes
        ):
            result = saved_analysis["result"]

            st.success("YOLO image analysis completed.")

            st.caption(
                f"Analysed file: {saved_analysis['filename']}"
            )

            metric_col, info_col = st.columns(2)

            with metric_col:
                st.metric(
                    "People detected",
                    result["person_count"],
                )

            with info_col:
                st.metric(
                    "Detection records",
                    len(result["detections"]),
                )

            image_congestion = analyse_congestion(
                [{"person_count": result["person_count"]}],
                camera_capacity=image_camera_capacity,
            )

            st.markdown("**Image congestion assessment**")
            image_status_col, image_occupancy_col, image_capacity_col = st.columns(3)

            with image_status_col:
                st.markdown("**Congestion level**")
                image_status = image_congestion["latest_status"]
                if image_status == "CRITICAL":
                    st.error(image_status)
                elif image_status == "CROWDED":
                    st.warning(image_status)
                elif image_status == "BUSY":
                    st.info(image_status)
                else:
                    st.success(image_status)

            image_occupancy_col.metric(
                "Estimated camera occupancy",
                f"{image_congestion['latest_occupancy_percent']:.1f}%",
            )
            image_capacity_col.metric(
                "Configured capacity",
                f"{image_congestion['camera_capacity']:,} people",
            )

            st.caption(
                "This snapshot assessment compares the people detected in "
                "the image with the manually configured capacity. It does "
                "not measure movement, crowd trends or physical density. "
                "The capacity must match the actual area visible to the camera."
            )

            original_col, detected_col = st.columns(2)

            with original_col:
                st.markdown("**Original image**")
                st.image(
                    image_bytes,
                    use_container_width=True,
                )

            with detected_col:
                st.markdown("**YOLO detection result**")
                st.image(
                    result["annotated_image"],
                    use_container_width=True,
                )

            with st.expander("View detection confidence details"):
                if result["detections"]:
                    st.dataframe(
                        [
                            {
                                "Person": index + 1,
                                "Confidence": (
                                    f"{item['confidence'] * 100:.1f}%"
                                ),
                            }
                            for index, item in enumerate(
                                result["detections"]
                            )
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.info(
                        "No people were detected above the "
                        "selected confidence threshold."
                    )

            st.info(
                "This count represents people visible and detected "
                "in the uploaded image. It is not automatically the "
                "total number of people in the selected venue zone. "
                "Camera coverage and calibration are needed for "
                "reliable zone occupancy estimation."
            )

    st.divider()

    # YOLO video analysis
    active_video_result = None
    active_video_capacity = None
    st.subheader("YOLO video analysis")

    st.write(
        "Upload a recorded crowd video to detect people frame by frame "
        "and generate an annotated video."
    )

    uploaded_video = st.file_uploader(
        "Upload a crowd video",
        type=["mp4", "avi", "mov"],
        key="crowd_video_upload",
        help="Supported formats: MP4, AVI and MOV.",
    )

    if uploaded_video is not None:

        video_bytes = uploaded_video.getvalue()

        video_confidence = st.slider(
            "Video detection confidence",
            min_value=0.10,
            max_value=0.90,
            value=0.25,
            step=0.05,
            key="yolo_video_confidence",
        )

        frame_stride = st.selectbox(
            "Frame sampling",
            options=[1, 2, 3, 5],
            index=1,
            format_func=lambda value: (
                f"Every {value} frame"
                if value == 1
                else f"Every {value} frames"
            ),
            help=(
                "Lower values process more frames but take longer. "
                "Every 2 frames is a reasonable starting point."
            ),
            key="yolo_video_stride",
        )

        st.caption(
            "Video processing runs on your CPU. Longer videos and "
            "processing every frame will take more time."
        )

        camera_capacity = st.number_input(
            "Estimated capacity of this camera's monitored area",
            min_value=1,
            max_value=10000,
            value=50,
            step=1,
            help=(
                "Set the approximate number of people that can occupy "
                "the area covered by this camera. The default is only "
                "a placeholder and must be calibrated for the actual area."
            ),
            key="camera_congestion_capacity",
        )

        if st.button(
            "Analyse video with YOLO",
            type="primary",
            key="analyse_crowd_video",
        ):
            input_path = None
            output_path = None

            try:
                with tempfile.NamedTemporaryFile(
                    suffix=os.path.splitext(uploaded_video.name)[1],
                    delete=False,
                ) as input_file:
                    input_file.write(video_bytes)
                    input_path = input_file.name

                with tempfile.NamedTemporaryFile(
                    suffix=".mp4",
                    delete=False,
                ) as output_file:
                    output_path = output_file.name

                with st.spinner(
                    "YOLO is processing your video. "
                    "Please wait..."
                ):
                    video_result = process_video(
                        video_path=input_path,
                        output_path=output_path,
                        confidence=video_confidence,
                        frame_stride=frame_stride,
                    )

                    with open(output_path, "rb") as processed_file:
                        annotated_video_bytes = processed_file.read()

                    st.session_state["yolo_video_result"] = {
                        "video_bytes": video_bytes,
                        "annotated_video_bytes": annotated_video_bytes,
                        "filename": uploaded_video.name,
                        "result": video_result,
                        "confidence": video_confidence,
                        "frame_stride": frame_stride,
                    }

                st.success("YOLO video analysis completed.")

            except Exception as error:
                st.error(f"Video analysis failed: {error}")

            finally:
                if input_path and os.path.exists(input_path):
                    os.remove(input_path)

                if output_path and os.path.exists(output_path):
                    os.remove(output_path)

        saved_video = st.session_state.get(
            "yolo_video_result"
        )

        if (
            saved_video is not None
            and saved_video["video_bytes"] == video_bytes
            and saved_video["confidence"] == video_confidence
            and saved_video["frame_stride"] == frame_stride
        ):
            video_result = saved_video["result"]
            active_video_result = video_result
            active_video_capacity = camera_capacity

            st.success("Video processing results are ready.")

            st.caption(
                f"Analysed file: {saved_video['filename']}"
            )

            # Video metrics
            metric1, metric2, metric3, metric4 = st.columns(4)

            metric1.metric(
                "Peak people detected",
                video_result["peak_people"],
            )

            metric2.metric(
                "Average people detected",
                video_result["average_people"],
            )

            metric3.metric(
                "Frames processed",
                video_result["processed_frames"],
            )

            metric4.metric(
                "Video duration",
                f"{video_result['duration_seconds']:.1f} sec",
            )

            # ByteTrack tracking metrics
            st.markdown("**ByteTrack person tracking**")

            tracking_col1, tracking_col2, tracking_col3, tracking_col4 = (
                st.columns(4)
            )

            tracking_col1.metric(
                "Unique track IDs",
                video_result["unique_track_ids"],
            )

            tracking_col2.metric(
                "Tracked detections",
                f"{video_result['tracked_detections']:,}",
            )

            tracking_col3.metric(
                "Peak tracked people",
                video_result["peak_tracked_people"],
            )

            tracking_col4.metric(
                "Average tracked people",
                video_result["average_tracked_people"],
            )

            # Crowd movement intelligence
            st.markdown("**Crowd movement intelligence**")

            movement_col1, movement_col2, movement_col3, movement_col4 = (
                st.columns(4)
            )

            movement_col1.metric(
                "Peak moving people",
                video_result["peak_moving_people"],
            )

            movement_col2.metric(
                "Average moving people",
                video_result["average_moving_people"],
            )

            movement_col3.metric(
                "Peak stationary people",
                video_result["peak_stationary_people"],
            )

            movement_col4.metric(
                "Average speed",
                f"{video_result['average_movement_speed_px_s']:.2f} px/s",
            )

            direction_labels = {
                "LEFT": "Left",
                "RIGHT": "Right",
                "UP": "Up",
                "DOWN": "Down",
                "STATIONARY": "Stationary",
            }

            direction_data = video_result["direction_totals"]
            direction_fig = go.Figure(
                data=[
                    go.Bar(
                        x=[direction_labels[key] for key in direction_data],
                        y=list(direction_data.values()),
                        marker_color=[
                            "#22D3EE", "#3B82F6", "#A78BFA",
                            "#FB923C", "#FBBF24",
                        ],
                    )
                ]
            )
            direction_fig.update_layout(
                title="Movement direction observations",
                height=300,
                margin=dict(l=10, r=10, t=45, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#E6EDF7"),
                xaxis_title="Direction",
                yaxis_title="Tracking observations",
                yaxis=dict(
                    rangemode="tozero",
                    gridcolor="rgba(148,163,184,0.12)",
                ),
                xaxis=dict(gridcolor="rgba(148,163,184,0.12)"),
                showlegend=False,
            )
            st.plotly_chart(
                direction_fig,
                use_container_width=True,
            )

            movement_trend_fig = go.Figure()
            movement_trend_fig.add_trace(
                go.Scatter(
                    x=[item["timestamp_seconds"] for item in video_result["frame_counts"]],
                    y=[item["moving_count"] for item in video_result["frame_counts"]],
                    mode="lines+markers",
                    name="Moving people",
                    line=dict(color="#22D3EE", width=2),
                )
            )
            movement_trend_fig.add_trace(
                go.Scatter(
                    x=[item["timestamp_seconds"] for item in video_result["frame_counts"]],
                    y=[item["stationary_count"] for item in video_result["frame_counts"]],
                    mode="lines+markers",
                    name="Stationary people",
                    line=dict(color="#FBBF24", width=2),
                )
            )
            movement_trend_fig.update_layout(
                title="Moving vs stationary people over time",
                height=320,
                margin=dict(l=10, r=10, t=45, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#E6EDF7"),
                xaxis_title="Video time (seconds)",
                yaxis_title="People per sampled frame",
                yaxis=dict(
                    rangemode="tozero",
                    gridcolor="rgba(148,163,184,0.12)",
                ),
                xaxis=dict(gridcolor="rgba(148,163,184,0.12)"),
                legend=dict(orientation="h"),
            )
            st.plotly_chart(
                movement_trend_fig,
                use_container_width=True,
            )

            with st.expander("View individual tracking movement details"):
                movement_records = video_result["movement_summary"]
                if movement_records:
                    st.dataframe(
                        [
                            {
                                "Tracking ID": item["track_id"],
                                "Observations": item["observations"],
                                "Average speed (px/s)": item["average_speed_px_s"],
                                "Maximum speed (px/s)": item["maximum_speed_px_s"],
                                "Dominant direction": item["dominant_direction"],
                            }
                            for item in movement_records
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.info("No tracking movement records are available.")

            st.caption(
                "Movement speed is estimated in pixels per second. "
                "Direction totals count tracking observations, not unique people. "
                "Camera calibration is required for real-world speed measurements."
            )

            # Rule-based congestion analysis
            st.divider()
            st.subheader("Congestion detection")

            congestion_result = analyse_congestion(
                video_result["frame_counts"],
                camera_capacity=camera_capacity,
            )

            congestion_col1, congestion_col2, congestion_col3, congestion_col4 = (
                st.columns(4)
            )

            congestion_col1.metric(
                "Latest detected people",
                congestion_result["latest_people"],
            )

            congestion_col2.metric(
                "Peak detected people",
                congestion_result["peak_people"],
            )

            congestion_col3.metric(
                "Latest camera occupancy",
                f"{congestion_result['latest_occupancy_percent']:.1f}%",
            )

            congestion_col4.metric(
                "Peak camera occupancy",
                f"{congestion_result['peak_occupancy_percent']:.1f}%",
            )

            status_col, trend_col, capacity_col = st.columns(3)

            with status_col:
                st.markdown("**Current congestion level**")
                current_status = congestion_result["latest_status"]
                if current_status == "CRITICAL":
                    st.error(current_status)
                elif current_status == "CROWDED":
                    st.warning(current_status)
                elif current_status == "BUSY":
                    st.info(current_status)
                else:
                    st.success(current_status)

            with trend_col:
                st.markdown("**Crowd trend**")
                st.metric(
                    "Detected count trend",
                    congestion_result["crowd_trend"],
                )

            with capacity_col:
                st.markdown("**Configured camera capacity**")
                st.metric(
                    "People",
                    f"{congestion_result['camera_capacity']:,}",
                )

            st.markdown("**Congestion warning indicators**")
            for warning in congestion_result["warning_indicators"]:
                if "critical threshold" in warning.lower():
                    st.error(warning)
                elif (
                    "stationary" in warning.lower()
                    or "increasing" in warning.lower()
                ):
                    st.warning(warning)
                elif "busy threshold" in warning.lower():
                    st.info(warning)
                else:
                    st.success(warning)

            congestion_frame_data = congestion_result["frame_results"]
            congestion_fig = go.Figure()

            congestion_fig.add_trace(
                go.Scatter(
                    x=[
                        item["timestamp_seconds"]
                        for item in congestion_frame_data
                    ],
                    y=[
                        item["occupancy_percent"]
                        for item in congestion_frame_data
                    ],
                    mode="lines+markers",
                    name="Estimated camera occupancy",
                    line=dict(color="#22D3EE", width=3),
                    marker=dict(size=4),
                    fill="tozeroy",
                    fillcolor="rgba(34, 211, 238, 0.08)",
                )
            )

            for threshold, label, color in [
                (60, "Busy", "#FBBF24"),
                (75, "Crowded", "#FB923C"),
                (90, "Critical", "#F87171"),
            ]:
                congestion_fig.add_hline(
                    y=threshold,
                    line_dash="dot",
                    line_color=color,
                    annotation_text=f"{label}: {threshold}%",
                    annotation_position="top right",
                )

            congestion_fig.update_layout(
                title="Estimated camera occupancy over time",
                height=350,
                margin=dict(l=10, r=10, t=45, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#E6EDF7"),
                xaxis_title="Video time (seconds)",
                yaxis_title="Detected people / configured capacity (%)",
                yaxis=dict(
                    rangemode="tozero",
                    gridcolor="rgba(148,163,184,0.12)",
                ),
                xaxis=dict(gridcolor="rgba(148,163,184,0.12)"),
                showlegend=False,
            )

            st.plotly_chart(
                congestion_fig,
                use_container_width=True,
            )

            st.caption(
                "Congestion levels are rule-based estimates using detected "
                "people divided by the manually configured camera capacity. "
                "The capacity must be calibrated for the camera's actual "
                "field of view. This is not a validated crowd-density or "
                "stampede prediction system."
            )

            with st.expander("View frame-by-frame congestion details"):
                st.dataframe(
                    [
                        {
                            "Time (seconds)": item["timestamp_seconds"],
                            "People detected": item["person_count"],
                            "Moving people": item["moving_count"],
                            "Stationary people": item["stationary_count"],
                            "Occupancy (%)": item["occupancy_percent"],
                            "Congestion": item["status"],
                            "Capacity status": item["capacity_status"],
                        }
                        for item in congestion_frame_data
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

            # Annotated video playback
            st.markdown("**YOLO annotated video**")

            st.video(
                saved_video["annotated_video_bytes"],
                format="video/mp4",
            )

            # People detection trend
            st.markdown("**People detected over time**")

            frame_data = video_result["frame_counts"]

            trend_fig = go.Figure()

            trend_fig.add_trace(
                go.Scatter(
                    x=[
                        item["timestamp_seconds"]
                        for item in frame_data
                    ],
                    y=[
                        item["person_count"]
                        for item in frame_data
                    ],
                    mode="lines+markers",
                    name="People detected",
                    line=dict(color="#22D3EE", width=3),
                    marker=dict(size=5),
                    fill="tozeroy",
                    fillcolor="rgba(34, 211, 238, 0.08)",
                )
            )

            trend_fig.add_trace(
                go.Scatter(
                    x=[
                        item["timestamp_seconds"]
                        for item in frame_data
                    ],
                    y=[
                        item["tracked_count"]
                        for item in frame_data
                    ],
                    mode="lines+markers",
                    name="People with tracking IDs",
                    line=dict(color="#A78BFA", width=2),
                    marker=dict(size=4),
                )
            )

            trend_fig.update_layout(
                height=350,
                margin=dict(l=10, r=10, t=25, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#E6EDF7"),
                xaxis_title="Video time (seconds)",
                yaxis_title="People per sampled frame",
                yaxis=dict(
                    rangemode="tozero",
                    gridcolor="rgba(148,163,184,0.12)",
                ),
                xaxis=dict(
                    gridcolor="rgba(148,163,184,0.12)"
                ),
                showlegend=True,
                legend=dict(orientation="h", y=1.12),
            )

            st.plotly_chart(
                trend_fig,
                use_container_width=True,
            )

            with st.expander("View frame detection details"):
                st.dataframe(
                    [
                        {
                            "Frame": item["frame"],
                            "Time (seconds)": item["timestamp_seconds"],
                            "People detected": item["person_count"],
                            "People with tracking IDs": item["tracked_count"],
                            "Moving people": item["moving_count"],
                            "Stationary people": item["stationary_count"],
                            "Average speed (px/s)": item["average_speed_px_s"],
                            "Directions": ", ".join(
                                f"{direction}: {count}"
                                for direction, count in item["directions"].items()
                                if count
                            ),
                            "Tracking IDs": ", ".join(
                                str(track_id)
                                for track_id in item["track_ids"]
                            ),
                        }
                        for item in frame_data
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

            st.info(
                "YOLO detects people in each sampled frame, while "
                "ByteTrack assigns temporary tracking IDs to link "
                "detections across consecutive processed frames. "
                "Movement direction and speed are estimated from changes "
                "in bounding-box centre positions. Speed is shown in "
                "pixels per second, not metres per second. Camera motion, "
                "perspective, detection jitter, occlusion and tracking-ID "
                "changes can affect these estimates. Direction totals are "
                "tracking observations, not unique-person counts. "
                "These video counts are not calibrated venue occupancy estimates."
            )

    st.divider()

    # Main crowd intelligence: use processed video results when available.
    # Otherwise retain the clearly labelled simulation as a fallback.
    st.divider()
    st.subheader("Crowd intelligence")

    if active_video_result is not None and active_video_result["frame_counts"]:
        video_frames = active_video_result["frame_counts"]
        latest_frame = video_frames[-1]
        latest_people = int(latest_frame["person_count"])
        capacity = int(active_video_capacity)
        occupancy = (latest_people / capacity * 100) if capacity > 0 else 0.0
        status = get_status(occupancy)
        movement_speed = float(
            active_video_result["average_movement_speed_px_s"]
        )
        saved_video_info = st.session_state.get("yolo_video_result", {})
        analysed_filename = saved_video_info.get("filename", "Uploaded video")

        st.success(f"RECORDED VIDEO DATA ACTIVE · {analysed_filename}")
        st.caption(
            "The metrics and trend below are calculated from the processed "
            "uploaded video. They describe that recording, not a live camera."
        )

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("People detected (latest sampled frame)", f"{latest_people:,}")
        col2.metric("Estimated camera occupancy", f"{occupancy:.1f}%")
        col3.metric("Average movement speed", f"{movement_speed:.2f} px/s")
        col4.metric("Net movement", "Not measured")

        st.write(
            f"**Congestion status:** {status}  |  "
            f"**Configured camera capacity:** {capacity:,} people"
        )
        st.caption(
            "Net entering/leaving movement is not calculated by the current "
            "video processor. It requires calibrated entry/exit lines or "
            "directional zone-crossing logic. Movement speed remains in pixels "
            "per second until camera calibration is available."
        )

        st.divider()
        st.subheader("Camera-based crowd trend")
        st.caption("Recorded video · occupancy calculated for each sampled frame")

        trend_times = [item["timestamp_seconds"] for item in video_frames]
        trend_occupancy = [
            (item["person_count"] / capacity * 100) if capacity > 0 else 0
            for item in video_frames
        ]
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=trend_times,
                y=trend_occupancy,
                mode="lines+markers",
                name="Detected occupancy",
                line=dict(color="#22D3EE", width=3),
                marker=dict(size=4),
                fill="tozeroy",
                fillcolor="rgba(34, 211, 238, 0.08)",
            )
        )
        for threshold, label, color in [
            (60, "Busy", "#FBBF24"),
            (75, "Crowded", "#FB923C"),
            (90, "Critical", "#F87171"),
        ]:
            fig.add_hline(
                y=threshold,
                line_dash="dot",
                line_color=color,
                annotation_text=f"{label}: {threshold}%",
                annotation_position="top right",
            )
        fig.update_layout(
            height=360,
            margin=dict(l=10, r=10, t=35, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#E6EDF7"),
            xaxis_title="Recorded video time (seconds)",
            yaxis_title="Estimated occupancy (%)",
            yaxis=dict(
                range=[0, max(105, max(trend_occupancy, default=0) + 5)],
                gridcolor="rgba(148,163,184,0.12)",
            ),
            xaxis=dict(gridcolor="rgba(148,163,184,0.12)"),
            legend=dict(orientation="h"),
        )
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Movement information")
        movement_col1, movement_col2, movement_col3 = st.columns(3)
        movement_col1.metric(
            "Moving people (latest sampled frame)",
            f"{int(latest_frame['moving_count']):,}",
        )
        movement_col2.metric(
            "Stationary people (latest sampled frame)",
            f"{int(latest_frame['stationary_count']):,}",
        )
        movement_col3.metric(
            "Average movement speed",
            f"{movement_speed:.2f} px/s",
        )

    else:
        st.info(
            "SIMULATED FALLBACK ACTIVE · Upload and analyse a video above "
            "to replace these figures with recorded-video results."
        )
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("People estimated", f"{population:,}")
        col2.metric("Occupancy", f"{occupancy:.1f}%")
        col3.metric("Movement speed", f"{speed:.2f} m/s")
        col4.metric("Net movement", f"{entering - leaving:+,}")
        st.write(
            f"**Zone status:** {status}  |  "
            f"**Capacity:** {capacity:,} people"
        )

        st.divider()
        st.subheader("Camera-based crowd trend")
        st.caption("SIMULATED DATA · Not generated from a connected camera")
        recent = zone_data.tail(60)
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=recent["time"],
                y=(recent["population"] / recent["capacity"] * 100),
                mode="lines",
                name="Simulated occupancy",
                line=dict(color="#22D3EE", width=3),
                fill="tozeroy",
                fillcolor="rgba(34, 211, 238, 0.08)",
            )
        )
        for threshold, label, color in [
            (60, "Busy", "#FBBF24"),
            (75, "Crowded", "#FB923C"),
            (90, "Critical", "#F87171"),
        ]:
            fig.add_hline(
                y=threshold,
                line_dash="dot",
                line_color=color,
                annotation_text=f"{label}: {threshold}%",
                annotation_position="top right",
            )
        fig.update_layout(
            height=360,
            margin=dict(l=10, r=10, t=35, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#E6EDF7"),
            xaxis_title="Simulation time",
            yaxis_title="Occupancy (%)",
            yaxis=dict(
                range=[0, 105],
                gridcolor="rgba(148,163,184,0.12)",
            ),
            xaxis=dict(gridcolor="rgba(148,163,184,0.12)"),
            legend=dict(orientation="h"),
        )
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Movement information")
        movement_col1, movement_col2 = st.columns(2)
        with movement_col1:
            st.metric("People entering", f"{entering:,}")
        with movement_col2:
            st.metric("People leaving", f"{leaving:,}")
        st.caption(
            "These movement figures are simulated. Upload and analyse a video "
            "to view actual detection-based movement observations above."
        )

    st.divider()
    st.info(
        "Uploaded-video metrics are based on YOLO detections and ByteTrack "
        "tracking observations. The main live camera preview remains simulated "
        "until a webcam or CCTV stream is connected. Zone-level venue occupancy "
        "also requires camera-to-zone calibration."
    )